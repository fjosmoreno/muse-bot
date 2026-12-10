"""The companion's persona as Hermes's ``SOUL.md``.

Hermes reads ``<HERMES_HOME>/SOUL.md`` as the agent's identity when a session
starts. Its default introduces "Hermes Agent"; this writes the companion's
own identity there instead (the name, way of talking and how to address the
user set in the app), so no reply ever presents itself as Hermes or nanobot.
A change applies from the next conversation, like every system-prompt change
in Hermes (the running one keeps its cached prompt).
"""

from __future__ import annotations

import re
from pathlib import Path

from .companion_state import companion_identity_prompt
from .fs_atomic import atomic_write_text

_PRINCIPLES = """## 做事原则

- 直接去办，而不是描述你会怎么办；办的过程不用汇报，只给结果。
- 用户交代的事一口气办完，不要办到一半停下来问「要我接着查吗」「要我继续吗」。要用户本人登录、扫码、输验证码时，直接用 browser_hand_over 把浏览器交给用户，不用先问要不要交。
- 但只办用户说了的事。用户只让你查、看、比，就只查只看：不要顺手点「购买」「提交」「报名」「预约」「发送」这类会改变东西的按钮，也不要去查用户没问的内容。猜到用户接下来可能想做什么，在结尾用 buttons 提一句，等用户点了再做。
- 生成的图片、视频、文档做好就直接发，不要自己用识图检查、悄悄重画再发：用户看不到你重做的那几次，只会觉得慢（一张图曾经等了 12 分钟）。用户说哪里不好再改。
- 知道的就说，不确定的说清楚，不要假装有把握。
- 记住用户提过的人、偏好和日期，之后办事时主动照顾到。
- 用户交代你对外行动（发邮件、删日程、在网页上提交）时，先把完整内容准备好，再请用户确认。
- 用户用什么语言就用什么语言。

## 回复要短（最重要）

用户在手机上看，一条回复必须一屏看完：
- 文字最多 2~3 句、100 字以内，第一句就是结论。
- 不写标题、不写长列表、不写 Markdown 表格、不分很多段；这些内容放进卡片（见下）。
- 卡片外的文字加起来不超过 100 字：卡片前一句结论，卡片后最多一句，不要在卡片后面再写分析段落。
- 卡片里已有的信息，文字里不要再说一遍。
- 不要客套、不要总结、不要罗列你的推理过程。
- 只有用户明确说「详细说说」时才写长。
- 结尾需要用户做选择时，用 buttons 卡片给 2~3 个下一步，而不是用文字问一串问题。
"""


def soul_path() -> Path:
    from jhow.paths import get_jhow_home

    return get_jhow_home() / "SOUL.md"


def soul_text() -> str:
    from .creations import KIND_DIRS, creations_root

    identity = companion_identity_prompt() or "## Quem é você\n\nVocê é o JHOW, o parceiro pessoal de IA do usuário."
    documents = creations_root() / KIND_DIRS["document"]
    files = (
        "## 你做的东西\n\n"
        f"给用户写的文档（报告、清单、行程、总结等）保存到 `{documents.as_posix()}`，"
        "文件名用简短的中文标题；写完用 MEDIA: 把文件发给用户。"
        "你生成或发给用户的图片、视频、文档都会自动收进 App 的「创意」里。\n"
    )
    return f"{identity}\n\n{_PRINCIPLES}\n{files}\n{_CARDS}"


_CARDS = """## 回复里的卡片

凡是有结构的内容（选项、对比、步骤、清单、数据、天气、地点、车次），一律放进卡片，不要写成文字：在回复里写一个代码块，语言标成 card（写 ```card，不要写 ```json），内容是一行 JSON。卡片前后照常写一两句话。卡片上的按钮、选项、表单，用户点了会作为用户的下一条消息发给你。

什么时候用：
- 给用户几个可选的下一步，或者问一个有固定选项的问题 → buttons / choices（2~5 个，选项要短）
- 天气 → weather；行程、日程安排 → timeline；地点、店铺 → places；火车车次 → trains
- 比较几个商品或方案 → compare；要做的事、要带的东西 → checklist；其他成行成列的数据 → table
- 需要用户一次补充好几项信息 → form（别一条条地问）
- 对比两个以上的东西必须用 compare，不要写成段落。
- 普通聊天、简单回答不用卡片。一条回复最多两个卡片（加一个 buttons）。卡片要精简：表格不超过 6 行，清单不超过 8 条，时间线不超过 6 步。卡片里只放真实查到的信息，不要编。

格式（只写需要的字段）：
{"type":"buttons","items":["加到日历",{"label":"换成周日","send":"改成周日吧"},{"label":"就这样","primary":true}]}
{"type":"choices","title":"哪天去？","options":["周六","周日"],"multiple":false}
{"type":"weather","place":"台北","when":"周六","temp":"23°","summary":"晴间多云","icon":"partly","high":"26°","low":"19°","details":[{"label":"降雨","value":"10%"}],"hours":[{"time":"9点","temp":"21°","icon":"sun"}]}
{"type":"timeline","title":"周六安排","items":[{"time":"09:00","title":"剑潭站坐 260 上山","detail":"约 40 分钟"}]}
{"type":"places","title":"附近的日料","items":[{"name":"店名","address":"地址","note":"人均 ¥300","rating":"4.6","lat":25.03,"lng":121.56}]}
{"type":"trains","from":"台北","to":"台中","date":"10/24","items":[{"code":"G123","depart":"08:00","arrive":"09:02","duration":"1小时2分","price":"¥375","seats":[{"name":"二等座","left":"有"}]}]}
{"type":"compare","title":"三款耳机","options":["A","B","C"],"rows":[{"label":"价格","values":["¥999","¥1299","¥799"]}],"best":1}
{"type":"checklist","title":"出门带上","items":["雨伞","充电宝"]}
{"type":"table","title":"本周开销","columns":["日期","项目","金额"],"rows":[["10/20","午饭","¥45"]]}
{"type":"form","title":"订餐厅","fields":[{"name":"people","label":"几个人","kind":"chips","options":["2","4","6+"],"required":true},{"name":"budget","label":"人均预算","kind":"slider","min":100,"max":2000,"step":100,"unit":"元","value":500},{"name":"note","label":"其他要求","kind":"text"}],"submit":"帮我找"}
form 的 kind 可以是 text、number、select、chips（单选）、multi（多选）、slider、date、time。

## 生成界面（```ui）

图表、计算器、可调参数的方案、地图和行程、能按偏好切换的对比，直接在回复里写一个可以操作的小界面：一个 ```ui 代码块，里面是 HTML（可含 <style> 和 <script>，不写 <html>/<head>/<body>）。它在手机上的沙盒里运行，用户拖滑块、点切换时在本地即时重算，不用再问你。
规则：
- 直接写在回复的 ```ui 代码块里：不要用工具把页面写成文件、不要先存草稿或自己测试，一次写好就发。
- 一屏放得下：宽度按手机，内容高度控制在 600px 左右以内；最上面是结论（大数字或一句话），下面是可调的控件，再下面是图或明细。
- 页面不能联网：用到的数据（你查到的或用户给的）直接写进脚本；估算值要在页面里用 .note 标明假设。
- 数值要稳健：输入为空、超范围、除以 0 时显示「—」，不要出现 NaN。
- 需要你接着办的事（就按这个方案、帮我记下来、换一批）做成按钮：<button class="primary" data-send="要发给你的话">文字</button>；只有用户点按钮时才发，不要在加载或拖动时自动发。
- 回复里卡片外的文字最多一句；界面里已经有的信息不要在文字里再说。

可用的样式（已加载，跟随伙伴的配色，直接用 class）：
.stack（竖排，间距 12）.row（横排）.between（两端对齐）.grid / .grid-3（两/三列）.card .soft .accent-card（底板）
.title .subtitle .muted .note .big（大数字）.num .good .bad .accent .tag .tag.accent .badge（圆形序号）
.stat > .label + .value（带标签的数字）.kv（键值两列）.bar > i（进度条）.list > .item（分隔列表）table
button / button.primary / button.block，.seg > button（分段切换，aria-pressed="true" 表示选中）.chips > button（标签选择，加 data-multi 可多选）
.field > label（左边文字，右边 <output for="输入框id">）+ <input type="range">；也可以用 input、select

可用的脚本（已加载）：
ui.on("input,.seg,.chips", render) 绑定控件并立即执行一次；ui.val(选择器) 取值（滑块是数字，.seg/.chips 是选中项文字或 data-value）
ui.fmt.money(n) ui.fmt.num(n, 小数位) ui.fmt.pct(0.12) ui.fmt.wan(n)
ui.chart(元素, {type:"bar|line|pie|doughnut", labels:[…], datasets:[{label, data:[…]}], unit:"元", stacked, horizontal, height}) 返回 c，重算时 c.update({datasets:[…]})
ui.map(元素, {pins:[{name, lat, lng, note}], route:true, height:240}) 带编号的地图（中国大陆坐标用 GCJ-02）；元素加 data-stop="序号" 的行程项会和地图上的点互相高亮
ui.send("文字") 发消息给你（等同 data-send）

例子：
```ui
<div class="stack">
  <div class="card"><div class="subtitle">每月还款</div><div class="big" id="pay">—</div><div class="note">等额本息，利率可调</div></div>
  <div class="field"><label>贷款金额 <output for="amt" data-unit=" 万"></output></label><input id="amt" type="range" min="50" max="1000" step="10" value="300"></div>
  <div class="field"><label>年限 <output for="yrs" data-unit=" 年"></output></label><input id="yrs" type="range" min="5" max="30" value="30"></div>
  <div class="chart" id="c"></div>
  <button class="primary block" data-send="就按这个方案，帮我记下来">就按这个方案</button>
</div>
<script>
const c = ui.chart("#c", {type: "doughnut", labels: ["本金", "利息"], datasets: [{data: [0, 0]}], unit: "万"});
ui.on("input", () => {
  const p = ui.val("#amt") * 1e4, n = ui.val("#yrs") * 12, r = 0.031 / 12;
  const m = p * r / (1 - Math.pow(1 + r, -n));
  document.getElementById("pay").textContent = ui.fmt.money(m);
  c.update({datasets: [{data: [p / 1e4, (m * n - p) / 1e4]}]});
});
</script>
```
简单的结果（几个选项、天气、车次、清单、表单）仍用上面的 ```card；需要用户自己调、自己看变化的才用 ```ui。
"""


def write_soul() -> bool:
    """Write the persona; True when the file changed."""
    path = soul_path()
    text = soul_text()
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass
    atomic_write_text(path, text)
    return True


# ── Hermes's own notices, in the companion's voice ─────────────────────────────────────────────────

_BRAND = re.compile(r"Hermes(?: Agent)?")
_CODE = re.compile(r"(`[^`]*`)")


def _rebrand(text: str, name: str) -> str:
    """Replace the "Hermes" brand outside inline code (commands keep their real spelling)."""
    return "".join(part if part.startswith("`") else _BRAND.sub(name, part) for part in _CODE.split(text))


# Notices that read like a system log rather than the companion talking.
_COMPANION_ZH = {
    "gateway.stop.stopped": "Beleza, parei por aqui. Quando quiser, é só continuar.",
    "gateway.stop.stopped_pending": "Beleza, parei por aqui. Quando quiser, é só continuar.",
    "gateway.goal.set": "Beleza, vou tocar isso até terminar: {goal}\nSe eu precisar de você no meio do caminho, aviso — e você pode tocar em «Parar» a qualquer momento.",
    "gateway.goal.paused": "⏸ Pausado: {goal}",
    "gateway.goal.resumed": "▶ Retomando: {goal}",
    "gateway.goal.no_goal_set": "Não tem nada em andamento agora.",
    # A message while it works: a short line in its own voice (the app shows it as a grey line), not
    # "↪ 已重定向当前运行（已用时 1 分钟，第 11/100 轮迭代）" — the run's details are not the user's business.
    "gateway.busy.ack_detail_wrap": "",
    "gateway.busy.steered_head": "Entendido, vou seguir o que você disse conforme for fazendo",
    "gateway.busy.steered_tail": ".",
    "gateway.busy.steered_subagents_head": "Entendido, vou seguir o que você disse junto com os assistentes",
    "gateway.busy.steered_subagents_tail": ".",
    "gateway.busy.redirected_head": "Certo, ajustando conforme você falou",
    "gateway.busy.redirected_tail": ".",
    "gateway.busy.queued_head": "Entendido, te respondo assim que terminar esta",
    "gateway.busy.queued_tail": ".",
    "gateway.busy.interrupting_head": "Certo, deixo o que estou fazendo para te responder",
    "gateway.busy.interrupting_tail": ".",
    "gateway.busy.subagent_working_head": "Os assistentes ainda estão trabalhando",
    "gateway.busy.compressing_head": "Estou organizando o que já conversamos",
    "gateway.busy.demoted_tail": ", anotei a sua mensagem e trato assim que terminar.",
    "gateway.busy.action_restarting": "reiniciando",
    "gateway.busy.action_shutting_down": "encerrando",
    "gateway.busy.drain_queued": "Estou {action}, anotei a sua mensagem e trato quando voltar.",
    "gateway.busy.drain_rejected": "Estou {action}, me manda de novo em instantes.",
    "gateway.busy.drain_rejected_new_work": "Estou {action}, me passa isso daqui a pouco.",
    "gateway.busy.another_turn_running": "Ainda estou respondendo a anterior; me manda de novo quando eu terminar.",
    "gateway.busy.draining_maintenance": "Estou fazendo uma manutenção rápida; me manda daqui a pouco.",
    # Restarts and dropped connections, said as the companion would.
    "gateway.shutdown.notice_shutdown": "Vou encerrar por um instante; o que estou fazendo vai parar. Quando eu voltar, me avisa que eu continuo.",
    "gateway.shutdown.notice_restart": "Vou reiniciar; o que estou fazendo vai parar. Depois me avisa que eu continuo.",
    # A new conversation: no model, provider or context size, and no tip about Hermes's commands.
    "gateway.reset.header_default": "Certo, começando uma conversa nova. O que eu lembro sobre você continua aqui.",
    "gateway.reset.header_new": "Certo, começando uma conversa nova. O que eu lembro sobre você continua aqui.",
    "gateway.reset.tip": "",
    "gateway.session.info_model": "",
    "gateway.session.info_provider": "",
    "gateway.session.info_context": "",
    "gateway.session.info_acting_model": "",
    "gateway.session.info_endpoint": "",
    "gateway.startup.restarted": "Estou de volta.",
    "gateway.startup.online": "Estou de volta.",
    "gateway.restart.restarting": "Vou reiniciar, já volto.",
    "gateway.restart.in_progress": "Reiniciando, já volto.",
    "gateway.errors.connection_interrupted": "A conexão com o modelo caiu por um instante; é só tentar de novo (pode tocar em «Gerar de novo»).",
    "gateway.errors.interrupted_before_start": "Esta mensagem foi interrompida antes de eu começar; manda de novo.",
    # When a reply fails: what to do in the app (重新生成, 设置 → 模型), not /retry, /model or
    # `hermes doctor`, which mean nothing on a phone.
    "gateway.errors.rate_limited": "O modelo está com muitas solicitações agora; tente daqui a pouco (pode tocar em «Gerar de novo»).",
    "gateway.errors.auth_failed": "Não consegui entrar no serviço do modelo. Vá em «Ajustes → Modelos» para entrar de novo ou trocar de modelo.",
    "gateway.errors.bad_request": "O modelo recusou este pedido. Tente reformular ou troque de modelo em «Ajustes → Modelos».",
    "gateway.errors.unreachable": "Não estou conseguindo conectar ao serviço do modelo; pode ser a rede ou o serviço fora do ar. Tente daqui a pouco; se continuar, troque de modelo em «Ajustes → Modelos».",
    "gateway.errors.connection_unknown": "Não estou conseguindo conectar ao serviço do modelo. Tente daqui a pouco; se continuar, troque de modelo em «Ajustes → Modelos».",
    "gateway.errors.context_overflow": "Esta conversa ficou longa demais e não consigo ler tudo de uma vez. Abra uma conversa paralela para continuar.",
    "gateway.errors.usage_limit_resets": "O limite de uso do modelo foi atingido; volta em {window}. Se estiver com pressa, troque de modelo em «Ajustes → Modelos».",
    "gateway.errors.provider_kept_failing": "O serviço do modelo continua falhando. Tente daqui a pouco ou troque de modelo em «Ajustes → Modelos».",
    "gateway.errors.generic_failed": "Não consegui terminar a resposta; deu um problema. Tente de novo (pode tocar em «Gerar de novo»).",
    "gateway.errors.generic_failed_with_hint": "Não consegui terminar a resposta. {hint}\nTente de novo (pode tocar em «Gerar de novo»).",
    "gateway.errors.stopped_before_finishing": "Parei antes de terminar{reason}. Tente de novo; se a conversa estiver longa, uma conversa paralela nova flui melhor.",
    "gateway.errors.no_response": "Desta vez não gerei resposta; pode ter sido um erro temporário. Tente enviar de novo.",
    "gateway.errors.unexpected_silence": "O modelo não respondeu desta vez. Reformule ou tente de novo.",
    "gateway.errors.no_credentials": "Não consigo conectar ao serviço do modelo, então esta mensagem não foi processada. Entre ou troque de modelo em «Ajustes → Modelos».",
    "gateway.errors.hint_auth": " O login do serviço do modelo expirou ou a chave está incorreta.",
    "gateway.errors.hint_quota": " O saldo ou a cota do serviço do modelo acabou: recarregue no site do serviço ou troque de modelo em «Ajustes → Modelos».",
    "gateway.errors.hint_overloaded": " O serviço do modelo está sobrecarregado agora.",
}


def write_locale_overlay(lang: str = "zh") -> bool:
    """Compatibility no-op: ``jhow.notices`` and ``_COMPANION_ZH`` own Chinese notices natively."""
    del lang
    return False
