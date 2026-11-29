"""Export a small Herdr handoff from one live read-only snapshot."""

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def pick(items, query, key, kind):
    matches = [item for item in items if item[key] == query]
    if not matches:
        matches = [item for item in items if item.get("label") == query]
    if len(matches) != 1:
        raise ValueError(f"{kind} {query!r} の一致件数は {len(matches)}。ID を確認してください")
    return matches[0]


def collect(snapshot, args):
    workspaces = snapshot["workspaces"]
    tabs = snapshot["tabs"]
    if args.workspace:
        workspaces = [pick(workspaces, args.workspace, "workspace_id", "workspace")]
    allowed = {row["workspace_id"] for row in workspaces}
    tabs = [tab for tab in tabs if tab["workspace_id"] in allowed]
    if args.tab:
        tabs = [pick(tabs, args.tab, "tab_id", "tab")]
        workspaces = [row for row in workspaces if row["workspace_id"] == tabs[0]["workspace_id"]]

    fields = ["id", "number", "focused"]
    if not args.redact_labels:
        fields.append("label")

    def metadata(row, kind):
        return {key: row[f"{kind}_id" if key == "id" else key] for key in fields}

    panes = snapshot["panes"]
    selected = {pane["pane_id"] for pane in panes if any(
        (pane["workspace_id"], pane["tab_id"]) == (tab["workspace_id"], tab["tab_id"])
        for tab in tabs
    )}
    conversations = {}
    for pane_id, conversation_id in args.conversation:
        if pane_id not in selected or pane_id in conversations or not conversation_id.strip():
            raise ValueError(f"会話IDに指定したペインが出力範囲外、重複、または ID が空です: {pane_id}")
        conversations[pane_id] = conversation_id
    return [
        metadata(workspace, "workspace")
        | {
            "tabs": [
                metadata(tab, "tab")
                | {
                    "panes": [
                        {
                            "id": pane["pane_id"],
                            "agent": pane.get("agent"),
                            "status": pane.get("agent_status"),
                            "conversation_id": conversations.get(pane["pane_id"]),
                            "focused": pane["focused"],
                        }
                        for pane in panes
                        if (pane["workspace_id"], pane["tab_id"])
                        == (workspace["workspace_id"], tab["tab_id"])
                    ]
                }
                for tab in tabs
                if tab["workspace_id"] == workspace["workspace_id"]
            ]
        }
        for workspace in workspaces
    ]


def artifact(path):
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"通常ファイルを指定してください: {path}")
    before = path.stat()
    with path.open("rb") as file:
        sha = hashlib.file_digest(file, "sha256").hexdigest()
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_ino, after.st_size, after.st_mtime_ns
    ):
        raise ValueError(f"取得中に成果物が更新されました: {path}")
    return {"path": str(path), "bytes": after.st_size, "sha256": sha}


def plain(value):
    return "".join(
        f"\\{c}" if c in '\\`*_{}[]<>()#+!|' else c
        for c in " ".join(str(value).splitlines())
    )


def markdown(report):
    lines = ["# Herdr 引き継ぎ", "", f"取得日時 {report['captured_at']}",
             f"接続先 {plain(report['target'])}", ""]
    if report["current_conversation_id"]:
        lines.extend([f"出力元の会話ID `{plain(report['current_conversation_id'])}`", ""])
    lines.extend([
        "| ワークスペース | タブ | ペインID | エージェント | 状態 | 会話ID | フォーカス |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for workspace in report["workspaces"]:
        for tab in workspace["tabs"]:
            for pane in tab["panes"]:
                conversation = pane["conversation_id"]
                lines.append(
                    f"| {display(workspace)} | {display(tab)} | `{plain(pane['id'])}` | "
                    f"{plain(pane['agent'] or '—')} | {plain(pane['status'] or '不明')} | "
                    f"{code_id(conversation) if conversation else '未確認'} | "
                    f"{'✓' if pane['focused'] else '—'} |"
                )
    if report["artifacts"]:
        lines.extend(["", "## 成果物", "", "| VM上のパス | バイト数 | SHA-256 |", "| --- | ---: | --- |"])
        for row in report["artifacts"]:
            lines.append(f"| {plain(row['path'])} | {row['bytes']:,} | `{row['sha256']}` |")
    return "\n".join(lines).rstrip()


def code_id(value):
    if all(char.isalnum() or char in "-_:." for char in value):
        return f"`{value}`"
    return plain(value)


def display(row):
    return f"{row['number']}番 {plain(row.get('label') or '—')} (`{row['id']}`)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--session")
    target.add_argument("--machine")
    parser.add_argument("--rtk", action="store_true")
    parser.add_argument("--workspace")
    parser.add_argument("--tab")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--redact-labels", action="store_true")
    parser.add_argument("--artifact", type=Path, action="append", default=[])
    parser.add_argument("--conversation", nargs=2, metavar=("PANE_ID", "CONVERSATION_ID"),
                        action="append", default=[], help="verified pane-to-conversation association")
    args = parser.parse_args()
    if args.machine and args.artifact:
        parser.error("--artifact はこの端末のファイルです。リモートの場合は接続先で確認してください")
    command = ["rtk", "proxy", "herdr"] if args.rtk else ["herdr"]
    connection = "現在のローカル接続"
    if args.session:
        command.extend(["--session", args.session])
        connection = f"session {args.session}"
    if args.machine:
        command.extend(["--machine", args.machine])
        connection = f"machine {args.machine}"
    try:
        result = subprocess.run(
            [*command, "api", "snapshot"], capture_output=True, text=True, check=True, timeout=20
        )
        snapshot = json.loads(result.stdout)["result"]["snapshot"]
        report = {
            "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "target": connection,
            "current_conversation_id": os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID"),
            "workspaces": collect(snapshot, args),
            "artifacts": [artifact(path) for path in args.artifact],
        }
    except subprocess.CalledProcessError as error:
        print(f"Herdr の取得に失敗しました（終了コード {error.returncode}）", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print(f"共有情報を生成できません: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.format == "json" else markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
