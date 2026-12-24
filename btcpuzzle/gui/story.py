"""Long texts of the app in Simplified Chinese, English and French.

Traditional Chinese is derived from the Simplified text. The HTML is completed at display
time with the colours of the current theme ({h} = heading style, {muted} = secondary text).
"""

from . import style
from .i18n import t

_INTRO = {
    "role": ("区块链爱好者", "Blockchain enthusiast", "Passionné de blockchain"),
    "text": ("本软件为学习区块链与密码学而作，并非挖矿工具。<br>免费开源，请在所在地法律法规允许的范围内使用。",
             "Built for learning blockchain and cryptography, not for mining.<br>"
             "Free and open source. Please use it within the laws of your country.",
             "Conçu pour apprendre la blockchain et la cryptographie, pas pour miner.<br>"
             "Gratuit et open source. Merci de l'utiliser dans le respect des lois de votre pays."),
    "note": ("这是一个学习项目：解开谜题的概率微乎其微，请勿为此投入金钱。",
             "A learning project: the chance of solving a puzzle is vanishingly small. Please don't spend money on it.",
             "Un projet d'apprentissage : la probabilité de résoudre une énigme est infime. "
             "N'y dépensez pas d'argent."),
}


def intro(key):
    return t(*_INTRO[key])


_STORY_ZH = """
<h2 {h}>一笔 2015 年的神秘转账</h2>
<p>2015 年 1 月 15 日，一位至今<b>身份不明的匿名者</b>在比特币区块链上发出了一笔特殊的交易：
它一次性向 <b>256 个地址</b>转入了比特币，第 1 个地址 0.001 BTC，第 2 个 0.002 BTC……
第 N 个地址 N × 0.001 BTC。</p>
<p>这些地址的私钥不是随机生成的，而是被刻意“缩小”了：
<b>第 N 号谜题的私钥，一定落在 2<sup>N-1</sup> 到 2<sup>N</sup> 之间。</b>
第 1 题的私钥就是 1，第 2 题是 2 或 3，第 20 题在约 52 万到 105 万之间……
编号每加 1，范围就翻一倍，难度呈指数增长。谁先算出私钥，谁就能取走地址里的比特币。
这就是著名的“比特币谜题”（Bitcoin Puzzle Transaction）。</p>

<h2 {h}>创建者后来做了什么</h2>
<p><b>2017 年</b>，创建者把 #161 – #256 号地址（范围大到不可能被破解）里的币转走，追加到了前 160 个地址里。</p>
<p><b>2019 年</b>，创建者从 #65、#70、#75 …… #160 这些“每隔 5 个”的地址各发出一笔很小的交易。
这一步意义重大：花费比特币时，地址的<b>公钥</b>会被公开在链上；有了公钥，就能用比暴力穷举快得多的算法去找私钥。</p>
<p>同年，创建者以 <i>saatoshi_rising</i> 的名字在 bitcointalk 论坛发帖解释：这些私钥没有任何隐藏规律，
只是从一个确定性钱包里连续生成、再截短到指定位数；整个谜题只是
<b>“一个粗略衡量社区破解能力的工具”</b>。</p>
<p><b>2023 年</b>，创建者把所有未解谜题的奖金提高到原来的 10 倍：<b>第 N 题现在约有 N / 10 BTC</b>。
低编号的题目已被全世界的爱好者陆续解开，越往后越难。</p>

<h2 {h}>本软件挑战的两道题</h2>
<table cellspacing="0" cellpadding="8" width="100%">
<tr style="color:{muted}"><td>题目</td><td>奖金</td><td>链上已知</td><td>方法</td><td>平均工作量</td></tr>
<tr><td><b>#71</b></td><td>约 7.1 BTC</td><td>只有地址</td><td>暴力穷举（CPU / GPU）</td><td>约 2<sup>70</sup> 个私钥</td></tr>
<tr><td><b>#140</b></td><td>约 14 BTC</td><td>地址 + 公钥</td><td>Pollard 袋鼠算法（GPU）</td><td>约 2<sup>70.5</sup> 次跳跃</td></tr>
</table>
<p>#71 的公钥从未上链，只能一个个试：算出每个私钥对应的地址，再和目标比对。
#140 的公钥已公开，袋鼠算法只需约 2·√W 步（W 为范围宽度），而不是 W/2 步。
截至本软件编写时，这两道题都还没有被解开；你可以在任何区块浏览器上查看这两个地址的余额来确认。</p>

<h2 {h}>现实提醒</h2>
<p>在一块 RTX 4080 笔记本显卡上实测：#71 每秒约 10 亿个私钥，<b>平均需要约 1.9 万年</b>；
#140 每秒约 5100 万次跳跃，<b>期望约 100 万年</b>。</p>
<p>#71 像买彩票：每个私钥的命中机会都一样，所以“提前走运”是可能的。运行一整天，命中概率大约是 1/1400 万，
和买一注彩票中头奖差不多。#140 则几乎不存在提前撞中的可能。</p>
<p>请把它当作学习椭圆曲线密码学与 GPU 编程的项目。<b>不要为了它购买硬件、支付电费或租用云服务器。</b>
所有计算都在本机进行；除了你主动提交的留言，本软件不会联网发送任何数据。</p>
"""

_STORY_EN = """
<h2 {h}>A mysterious transaction in 2015</h2>
<p>On 15 January 2015 someone whose <b>identity is still unknown</b> sent an unusual Bitcoin
transaction: it paid into <b>256 addresses</b> at once, 0.001 BTC to the first, 0.002 BTC to the
second … N × 0.001 BTC to address number N.</p>
<p>The private keys of these addresses were not random. They were deliberately made small:
<b>the private key of puzzle #N lies between 2<sup>N-1</sup> and 2<sup>N</sup>.</b>
The key of #1 is 1, the key of #2 is 2 or 3, the key of #20 is between about 524,000 and 1,050,000 …
Each step up doubles the range, so the difficulty grows exponentially. Whoever finds a key first
can take the bitcoin at that address. This is the famous "Bitcoin Puzzle Transaction".</p>

<h2 {h}>What the creator did next</h2>
<p>In <b>2017</b> the creator moved the coins out of #161 – #256 (ranges far too large to ever be
searched) and added them to the first 160 addresses.</p>
<p>In <b>2019</b> the creator sent a tiny transaction from every fifth address: #65, #70, #75 … #160.
That mattered: spending bitcoin publishes the address's <b>public key</b> on chain, and with the
public key there are algorithms much faster than trying every key.</p>
<p>The same year, posting as <i>saatoshi_rising</i> on the bitcointalk forum, the creator explained
that there is no hidden pattern: the keys are consecutive keys from a deterministic wallet, cut down
to the required number of bits, and the whole puzzle is simply
<b>"a crude measuring instrument of the cracking strength of the community"</b>.</p>
<p>In <b>2023</b> the creator multiplied every unsolved prize by ten: <b>puzzle #N now holds about
N / 10 BTC</b>. The low numbers have been solved one after another by enthusiasts around the world;
each one is harder than the last.</p>

<h2 {h}>The two puzzles in this app</h2>
<table cellspacing="0" cellpadding="8" width="100%">
<tr style="color:{muted}"><td>Puzzle</td><td>Prize</td><td>Public on chain</td><td>Method</td><td>Average work</td></tr>
<tr><td><b>#71</b></td><td>about 7.1 BTC</td><td>address only</td><td>brute force (CPU / GPU)</td><td>about 2<sup>70</sup> keys</td></tr>
<tr><td><b>#140</b></td><td>about 14 BTC</td><td>address + public key</td><td>Pollard's kangaroo (GPU)</td><td>about 2<sup>70.5</sup> jumps</td></tr>
</table>
<p>The public key of #71 has never appeared on chain, so keys must be tried one by one: compute the
address of each key and compare it with the target. The public key of #140 is known, so the
kangaroo algorithm needs about 2·√W steps (W = width of the range) instead of W/2.
When this software was written, neither puzzle had been solved; you can check the balance of both
addresses in any block explorer.</p>

<h2 {h}>Reality check</h2>
<p>Measured on an RTX 4080 laptop GPU: #71 runs at about 1 billion keys per second, which means
<b>about 19,000 years on average</b>; #140 runs at about 51 million jumps per second, which means
<b>about 1,000,000 years expected</b>.</p>
<p>#71 is like a lottery: every key has the same small chance, so an early lucky hit is possible.
A full day of searching gives roughly a 1 in 14 million chance, about the same as one lottery
ticket winning the jackpot. #140 has practically no chance of an early hit.</p>
<p>Treat it as a project for learning elliptic-curve cryptography and GPU programming.
<b>Do not buy hardware or pay for electricity or cloud servers for it.</b>
Everything is computed on this computer; apart from messages you choose to send, the app sends
nothing over the network.</p>
"""

_STORY_FR = """
<h2 {h}>Une mystérieuse transaction en 2015</h2>
<p>Le 15 janvier 2015, une personne dont <b>l'identité reste inconnue</b> a envoyé une transaction
Bitcoin inhabituelle : elle a crédité <b>256 adresses</b> d'un coup, 0,001 BTC pour la première,
0,002 BTC pour la deuxième … N × 0,001 BTC pour l'adresse numéro N.</p>
<p>Les clés privées de ces adresses n'étaient pas aléatoires : elles ont été volontairement réduites.
<b>La clé privée de l'énigme n° N se trouve entre 2<sup>N-1</sup> et 2<sup>N</sup>.</b>
La clé du n° 1 vaut 1, celle du n° 2 vaut 2 ou 3, celle du n° 20 est comprise entre environ
524 000 et 1 050 000 … À chaque numéro, la plage double : la difficulté croît de façon exponentielle.
Le premier qui trouve une clé peut prendre les bitcoins de l'adresse. C'est la célèbre
« Bitcoin Puzzle Transaction ».</p>

<h2 {h}>Ce que le créateur a fait ensuite</h2>
<p>En <b>2017</b>, le créateur a retiré les bitcoins des adresses n° 161 à 256 (des plages bien trop
grandes pour être explorées) et les a ajoutés aux 160 premières.</p>
<p>En <b>2019</b>, il a envoyé une toute petite transaction depuis une adresse sur cinq : n° 65, 70, 75 … 160.
Ce geste compte : dépenser des bitcoins publie la <b>clé publique</b> de l'adresse sur la chaîne, et avec
la clé publique il existe des algorithmes bien plus rapides que l'essai de toutes les clés.</p>
<p>La même année, sous le pseudonyme <i>saatoshi_rising</i> sur le forum bitcointalk, le créateur a
expliqué qu'il n'y a aucun motif caché : ce sont des clés consécutives d'un portefeuille déterministe,
tronquées au nombre de bits voulu, et l'énigme n'est qu'<b>« un instrument de mesure grossier de la
force de calcul de la communauté »</b>.</p>
<p>En <b>2023</b>, il a multiplié par dix toutes les récompenses non réclamées : <b>l'énigme n° N
contient désormais environ N / 10 BTC</b>. Les petits numéros ont été résolus les uns après les autres
par des passionnés du monde entier ; chacun est plus difficile que le précédent.</p>

<h2 {h}>Les deux énigmes de cette application</h2>
<table cellspacing="0" cellpadding="8" width="100%">
<tr style="color:{muted}"><td>Énigme</td><td>Récompense</td><td>Public sur la chaîne</td><td>Méthode</td><td>Travail moyen</td></tr>
<tr><td><b>#71</b></td><td>environ 7,1 BTC</td><td>adresse seule</td><td>force brute (CPU / GPU)</td><td>environ 2<sup>70</sup> clés</td></tr>
<tr><td><b>#140</b></td><td>environ 14 BTC</td><td>adresse + clé publique</td><td>kangourou de Pollard (GPU)</td><td>environ 2<sup>70,5</sup> sauts</td></tr>
</table>
<p>La clé publique du n° 71 n'est jamais apparue sur la chaîne : il faut essayer les clés une par une,
calculer l'adresse de chacune et la comparer à la cible. Celle du n° 140 est connue : l'algorithme du
kangourou n'a besoin que d'environ 2·√W étapes (W = largeur de la plage) au lieu de W/2.
Au moment où ce logiciel a été écrit, aucune des deux n'était résolue ; vous pouvez vérifier le solde
des deux adresses dans n'importe quel explorateur de blocs.</p>

<h2 {h}>Retour à la réalité</h2>
<p>Mesuré sur un GPU de portable RTX 4080 : le n° 71 tourne à environ 1 milliard de clés par seconde,
soit <b>environ 19 000 ans en moyenne</b> ; le n° 140 à environ 51 millions de sauts par seconde,
soit <b>environ 1 000 000 d'années attendues</b>.</p>
<p>Le n° 71 ressemble à une loterie : chaque clé a la même petite chance, un coup de chance précoce est
donc possible. Une journée complète de recherche donne environ 1 chance sur 14 millions, à peu près
comme un ticket de loterie qui gagne le gros lot. Le n° 140 n'offre pratiquement aucune chance de
succès précoce.</p>
<p>Voyez-y un projet pour apprendre la cryptographie sur courbes elliptiques et la programmation GPU.
<b>N'achetez pas de matériel et ne payez ni électricité ni serveurs dans le cloud pour cela.</b>
Tout est calculé sur cet ordinateur ; en dehors des messages que vous choisissez d'envoyer,
l'application n'envoie rien sur le réseau.</p>
"""


def story_html():
    """The background story in the current language and theme."""
    return t(_STORY_ZH, _STORY_EN, _STORY_FR).format(
        h=f'style="color:{style.TEXT}; font-size:20px; margin-top:22px"', muted=style.MUTED)


_FOUND_ZH = """
<h2 style="color:{accent}">🎉 恭喜你！找到私钥了！</h2>
<p>你做到了几乎不可能的事。私钥<b>只</b>写在这个文件里（不会显示在屏幕上）：<br><code>{path}</code></p>
<p><b>为了安全领取 BTC，先什么都别做</b>，请逐条读完：</p>
<ol>
<li><b>私钥不要告诉任何人，包括本软件的作者。</b>不要把它粘贴到任何聊天软件、AI 助手、网站或论坛。
谁拿到私钥，谁就能拿走币。</li>
<li><b>不要公开广播交易</b>（不要用普通钱包或区块浏览器发送）。花费会暴露公钥：对 #71 来说，别人几秒钟就能据此算出私钥，
盯着内存池的机器人会用更高的手续费抢走奖金。正确的做法是把签好名的交易<b>私下直接提交给矿池</b>
（例如 MARA Slipstream 这类服务）。</li>
<li><b>需要帮助？</b>如果你信任本软件的作者，可以点下面的“联系作者”。作者会协助你把交易直接交给矿工打包。
整个过程你<b>都不需要、也不应该</b>发送私钥：交易在你自己的电脑上签名。注意，签好名的交易在被打包之前，
看到它的人也能算出私钥，所以只交给你真正信任的人。</li>
<li>把币转到一个你自己掌控、从未暴露过的新钱包。</li>
</ol>
<p style="color:{muted}">如果你愿意，也可以打赏作者：首页“打赏作者”里有 Solana 地址（SOL 或 USDC）。完全自愿，不影响任何帮助。</p>
"""

_FOUND_EN = """
<h2 style="color:{accent}">🎉 Congratulations! You found the key!</h2>
<p>You did the next-to-impossible. The key was written <b>only</b> to this file (it is not shown on screen):<br>
<code>{path}</code></p>
<p><b>To claim the BTC safely, do nothing yet</b>, and read every point:</p>
<ol>
<li><b>Tell no one the key, not even the author of this program.</b> Don't paste it into any chat, AI
assistant, website or forum. Anyone who has the key can take the coins.</li>
<li><b>Don't broadcast the transaction publicly</b> (no ordinary wallet, no block explorer). Spending reveals
the public key: for #71, others can then recover the key in seconds, and bots watching the mempool will
take the prize with a higher fee. Instead, submit the signed transaction <b>privately and directly to a
mining pool</b> (services such as MARA Slipstream).</li>
<li><b>Need help?</b> If you trust the author of this program, click "Contact the author" below. The author
will help you hand the transaction directly to a miner. You <b>never need to, and never should,</b> send
the key: the transaction is signed on your own computer. Note that until it is mined, anyone who sees the
signed transaction can also recover the key, so give it only to someone you truly trust.</li>
<li>Move the coins to a new wallet that you control and that has never been exposed.</li>
</ol>
<p style="color:{muted}">If you like, you can also tip the author: the Solana address (SOL or USDC) is under
"Tip the author" on the home page. Entirely voluntary; it changes nothing about the help.</p>
"""

_FOUND_FR = """
<h2 style="color:{accent}">🎉 Félicitations ! Vous avez trouvé la clé !</h2>
<p>Vous avez réussi le quasi-impossible. La clé a été écrite <b>uniquement</b> dans ce fichier (elle n'est pas
affichée à l'écran) :<br><code>{path}</code></p>
<p><b>Pour réclamer les BTC en sécurité, ne faites rien pour l'instant</b> et lisez chaque point :</p>
<ol>
<li><b>Ne donnez la clé à personne, pas même à l'auteur de ce programme.</b> Ne la collez dans aucune
messagerie, aucun assistant IA, aucun site ni forum. Quiconque possède la clé peut prendre les bitcoins.</li>
<li><b>Ne diffusez pas la transaction publiquement</b> (ni portefeuille ordinaire, ni explorateur de blocs).
Dépenser révèle la clé publique : pour le n° 71, d'autres peuvent alors retrouver la clé en quelques secondes,
et des robots qui surveillent la mempool prendront la récompense avec des frais plus élevés. Soumettez plutôt
la transaction signée <b>en privé, directement à un pool de minage</b> (services comme MARA Slipstream).</li>
<li><b>Besoin d'aide ?</b> Si vous faites confiance à l'auteur de ce programme, cliquez sur « Contacter
l'auteur » ci-dessous. L'auteur vous aidera à remettre la transaction directement à un mineur. Vous n'avez
<b>jamais besoin d'envoyer la clé, et ne devez jamais le faire</b> : la transaction est signée sur votre propre
ordinateur. Attention : tant qu'elle n'est pas minée, quiconque voit la transaction signée peut aussi
retrouver la clé ; ne la confiez qu'à quelqu'un en qui vous avez vraiment confiance.</li>
<li>Transférez les bitcoins vers un nouveau portefeuille que vous contrôlez et qui n'a jamais été exposé.</li>
</ol>
<p style="color:{muted}">Si vous le souhaitez, vous pouvez aussi faire un don à l'auteur : l'adresse Solana
(SOL ou USDC) se trouve sous « Soutenir l'auteur » sur la page d'accueil. Entièrement facultatif ; cela ne
change rien à l'aide.</p>
"""


def found_html(path):
    return t(_FOUND_ZH, _FOUND_EN, _FOUND_FR).format(path=path, accent=style.ORANGE, muted=style.MUTED)
