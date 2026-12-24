// 開いているページの見え方を測る（write-evidence-report）。
// 使い方: playwright-cli -s=<名前> eval "$(cat scripts/layout_probe.js)"
// ブラウザの開発者ツールに貼り付けて、末尾に () を足して呼んでもよい。
// 返り値は JSON 文字列。各タブを開き、図の描画を数秒待ってから呼ぶ。
() => {
  const vw = document.documentElement.clientWidth;
  const visible = el => {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  // 横スクロールを許した容器の中は、はみ出しに数えない
  const inScroller = el => {
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const ox = getComputedStyle(p).overflowX;
      if ((ox === 'auto' || ox === 'scroll') && p.scrollWidth > p.clientWidth) return true;
    }
    return false;
  };
  const label = el => {
    const id = el.id ? '#' + el.id : '';
    const cls = el.classList.length ? '.' + [...el.classList].slice(0, 2).join('.') : '';
    return el.tagName.toLowerCase() + id + cls;
  };

  const overflowers = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (!visible(el) || inScroller(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.right > vw + 1 || r.left < -1) {
      overflowers.push({ el: label(el), right: Math.round(r.right), text: (el.textContent || '').trim().slice(0, 40) });
      if (overflowers.length >= 8) break;
    }
  }

  // 囲みは画面に収まっているが、中の文字が改行できずに囲みを越えている要素（長い URL、読点と数字だけの並びなど）
  const textOverflow = [];
  for (const el of document.body.querySelectorAll('p, li, td, th, dd, figcaption, h1, h2, h3, h4, a, span, code')) {
    if (!visible(el) || inScroller(el)) continue;
    const s = getComputedStyle(el);
    if (s.overflowX !== 'visible' || s.display === 'inline') continue;
    if (el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) {
      textOverflow.push({ el: label(el), by: el.scrollWidth - el.clientWidth, text: (el.textContent || '').trim().slice(0, 40) });
      if (textOverflow.length >= 8) break;
    }
  }

  // 描画済みの図の文字の大きさ（画面上の px）
  const smallSvgText = [];
  for (const svg of document.querySelectorAll('svg')) {
    if (!visible(svg)) continue;
    let min = Infinity;
    for (const t of svg.querySelectorAll('text, foreignObject span, foreignObject div, foreignObject p')) {
      if (!visible(t)) continue;
      const h = t.getBoundingClientRect().height;
      if (h > 0 && (t.textContent || '').trim()) min = Math.min(min, h);
    }
    if (min < 11 && min !== Infinity) {
      const host = svg.closest('figure, .mermaid, section') || svg;
      smallSvgText.push({ el: label(host), minTextPx: Math.round(min * 10) / 10 });
    }
  }

  const mermaid = [...document.querySelectorAll('.mermaid')].filter(visible);
  const mermaidUnrendered = mermaid.filter(m => !m.querySelector('svg')).map(label);
  const mermaidErrors = [...document.querySelectorAll('[id^="dmermaid"], .mermaid .error-icon')].length;

  const brokenImages = [...document.images]
    .filter(i => visible(i) && i.complete && i.naturalWidth === 0)
    .map(i => i.getAttribute('src')?.slice(0, 80));

  const tables = [...document.querySelectorAll('table')].filter(visible);
  const wideTables = tables.filter(t => t.getBoundingClientRect().width > vw + 1 && !inScroller(t)).map(label);

  // スマホ版で閉じている折りたたみ。PC 版では空になる
  const folded = [...document.querySelectorAll('details:not([open])')].filter(visible)
    .map(d => (d.querySelector('summary')?.textContent || '').trim().slice(0, 60));
  const main = document.querySelector('main');

  return JSON.stringify({
    url: location.href,
    view: document.documentElement.dataset.view ?? null,
    viewport: [vw, document.documentElement.clientHeight],
    mainWidth: main ? Math.round(main.getBoundingClientRect().width) : null,
    folded,
    scrollWidth: document.documentElement.scrollWidth,
    overflow: document.documentElement.scrollWidth > vw + 1,
    overflowers,
    textOverflow,
    mermaidVisible: mermaid.length,
    mermaidUnrendered,
    mermaidErrors,
    smallSvgText,
    brokenImages,
    wideTables,
    activeTab: document.querySelector('[role=tab][aria-selected=true]')?.textContent?.trim() ?? null,
  });
}
