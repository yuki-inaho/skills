"""Harness² 可搬手順の、成果物の系譜に関わる最低限の回帰試験。

frontmatter や配布可能性だけでなく、提案・個別試行・構成・構成版の実行を
削除した変異を不合格にする。モデル品質の同等性を試験するものではない。
"""

from __future__ import annotations

from pathlib import Path

import pytest


SKILL = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "harness2-portable-workflow"
    / "SKILL.md"
)


def require_execution_lineage(text: str) -> None:
    """変更の採否から、実際に実行した版の成果物まで追えることを要求する。"""
    for phrase in (
        "汎用提案",
        "分野別提案",
        "提案担当は互いの案を提出まで見ず",
        "同じ元入力・条件で各案を 1 回ずつ実行",
        "各変更を組み合わせる",
        "決定版そのものを同条件で新たに実行",
        "候補の一つをそのまま採用した場合も再実行",
        "候補の得点を構成版へ転記しない",
        "版・動作・成果物を対応付ける",
        "実行した版／実出力／終了状態",
        "reflection には既存の rollout を使い",
        "正しさは、確定済みの BASE・決定版の出力を同じ原資料と評価基準で照合",
        "決定版の実行証跡が足りなければ部分実施",
    ):
        assert phrase in text


def test_execution_lineage_is_explicit() -> None:
    require_execution_lineage(SKILL.read_text(encoding="utf-8"))


def test_review_and_isolation_rules_are_explicit() -> None:
    text = SKILL.read_text(encoding="utf-8")
    for phrase in (
        "期待答案と非公開の評価資料は proposer / composer から隔離する",
        "計画時、二案の試行後、決定版の実行後・引渡し前",
        "入力・モデル・予算・権限が変わった時",
        "手順の完走: 完了・部分実施・比較無効",
        "今回の最終成果物の正しさ: 向上・同等・低下・不明",
        "本体の使用: 記録で確認・明示的な不使用・不明",
    ):
        assert phrase in text


@pytest.mark.parametrize(
    "removed_step",
    (
        "2. **両案を個別に試す。**",
        "3. **決定版を構成して実行する。**",
        "4. **振り返り、独立に照合する。**",
    ),
)
def test_removing_a_required_execution_step_is_detected(removed_step: str) -> None:
    text = SKILL.read_text(encoding="utf-8")
    lines = text.splitlines()
    start = lines.index(next(line for line in lines if line.startswith(removed_step)))
    end = next(
        (index for index in range(start + 1, len(lines)) if lines[index].startswith(("2. **", "3. **", "4. **", "5. **", "## "))),
        len(lines),
    )
    mutation = "\n".join(lines[:start] + lines[end:])
    with pytest.raises(AssertionError):
        require_execution_lineage(mutation)
