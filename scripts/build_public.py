"""Build GitHub Pages without publishing personal data or a broken local API UI."""
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
DIST=ROOT/'dist'
DIST.mkdir(exist_ok=True)
home=(ROOT/'index.html').read_text()
home=home.replace('href="/studio.html"','href="./studio.html"')
home=home.replace('录音、盲听、配稿与导出已接通。每一步检查通过后，再进入下一步。','Mac 桌面版已接通录音、盲听、配稿与导出。在线页面展示流程，声音制作在你的电脑完成。')
(DIST/'index.html').write_text(home)
shutil.copy2(ROOT/'studio.css',DIST/'studio.css')
(DIST/'.nojekyll').touch()
(DIST/'studio.html').write_text('''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>开启声音之旅 · 我的开口</title><link rel="stylesheet" href="./studio.css"><style>
.entry{max-width:1000px;margin:70px auto;padding:0 26px}.entry h1{font-size:clamp(38px,6vw,72px);line-height:1.2}.entry p,.entry li{font-size:17px;line-height:1.95;color:#c8bddb}.entry .glass{padding:36px;border-radius:30px}.entry a{display:inline-block;margin:12px 16px 0 0;padding:16px 24px;border-radius:16px;text-decoration:none}.primary{background:linear-gradient(120deg,#e4cbff,#bac9f6);color:#251b39}.secondary{border:1px solid #cdb6ec66;color:#e4d4f5}ol{padding-left:25px}
</style></head><body><header><a class="brand" href="./">◉ 我的开口</a><span>你的声音 · 你的表达</span><a href="./#workflow">了解制作流程</a></header><main class="entry"><p>从这里，开始你的声音作品</p><h1>在自己的电脑里，<br>让声音自然开口。</h1><section class="glass"><h2>打开你的声音工作台</h2><p>这个在线页面介绍制作流程。录音、模型和旁白保存在你的 Mac，声音克隆在桌面版运行。</p><a class="primary" href="rikakaikou://studio">打开「我的开口」桌面版</a><a class="secondary" href="http://127.0.0.1:8770/studio.html">打开已启动的本机工作台</a><ol><li>已安装桌面版：点上面的按钮，浏览器询问时选择打开「我的开口」。</li><li>从录音开始，完成检查后，点每页底部的「检查并进入下一步」。</li><li>还没安装：打开下方 GitHub 仓库，按说明安装到 Apple 芯片 Mac。</li></ol><p><a class="secondary" href="https://github.com/rikahe0303-bot/rika-kaikou#安装与运行">查看源码与安装说明</a></p></section><p>录音与参考 → 盲听选声音 → 文稿与配音 → 回听与改稿 → 后期与导出 → 可选音效</p></main></body></html>''')
# Public Pages deliberately has no local /api client or recordings.
(DIST/'studio.js').unlink(missing_ok=True)
print('GitHub Pages 构建完成：dist/')
