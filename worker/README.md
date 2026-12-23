# Autopilot worker

## 现在线上是什么样（2026-12-18，先读这一段）
- 只有一台机器：owner 的 Mac mini，用 launchd 跑，不是 Linux / systemd / Docker。下面凡是讲 Linux、pm2、Fly、Browserbase、「几台机器」的段落都是旧笔记，不是线上现状。
- `WORKER_MAC_SCRIPTS=on`：Phase A / Phase B / Step 2 跑 repo 里的 Mac 批次脚本（`tools/batch`、`tools/step2`、`tools/mrm-bot`）。worker 自己的 Merimen 步骤（`merimen_*.py`、`step2*.py`）不在线上跑；已经用批次脚本开始的案子不能靠关掉这个开关回滚。
- `WORKER_SLOTS=20`：最多 20 个案子同时跑，每个 Merimen 账号一个 Chrome（自动化 Chrome 的端口是 9322 起，9222 是 owner 自己手动用的）。
- 案件文件在 Cloudflare R2（`R2_*`），不是 Vercel Blob。
- 开关只认 `on`（`WORKER_MAC_SCRIPTS`、`WORKER_DOORBELL` 也认 `1` / `true`）。启动时 worker 会把每个开关的结果打印一行；写错的值会有一行 WARNING。另有八个「把某一步改回旧做法」的开关，平时都不设：`LANES`、`HEADSTART_EARLY`、`SETTLE_POLL`、`WORKER_SLIM`、`WORKER_PLAN_BESIDE_PHOTOS`、`MANUAL_PRICES`、`HINGE_CMT_RULE`、`UNTICK_THATCHAM`。写 `off`、`0` 或 `no` 就改回旧做法（各自改回什么：`egm-mac/design.md` 的 “Pause and rollback”）；启动时那一行是 `older way of a step asked for: …`，都没设就写 `none`。
- 合并之后：停掉 worker，在 `~/apc-worker/mrm` 里 `git pull`，然后 `HOME=~/apc-worker/home bash worker/mac_host/setup.sh`，再启动 worker。同一次合并又改脚本（`tools/`）又改 worker（`worker/`）时，**合并之前**就先停：没停的 worker 会自己拉 `main`，变成新脚本配旧程序，新的提示行它读不懂。不带 `HOME=` 会被脚本拒绝（那样更新的是 owner 自己的 `~/mrm-bot`）。
- 保存登录时遇到验证码：马上停下（状态写 `unknown`，不会自己再试），等用户重新保存登录（不再有输入验证码这一步）。
- 主要开关（Mac mini 上的值）：`WORKER_MAC_SCRIPTS=on`；`MERIMEN_WRITES=on` 加 `WORKER_SUBMIT=on`，而且 `MERIMEN_DRYRUN` 关 = 脚本真的保存到 Merimen（只是保存，不会提交给保险公司）；`MERIMEN_LOGIN=on`、`MERIMEN_RELOGIN=on` = 自己登录、被踢出后自己重登；`WORKER_HEADSTART`、`WORKER_SLIM` 默认开，提前规划同时最多 6 个（`WORKER_HEADSTART_MAX`）；`WORKER_CHROME_AUTO` 关（自动给新公司开 Chrome，分阶段上线还没做完）；`APPLYALL` 关（要先在 owner 指定的一个案子上真跑一次没问题；以前的备用案件 22322366 现在是真的案子，不能拿来试，见 playbook 02）；`WORKER_DOORBELL=on` 加 `WORKER_IDLE_FULL_SECONDS=86400` = 没事时不碰数据库，保底巡检一天一次（owner 选的）。`JEV_PAGES=1` 时 Jev 另外看一眼文件页面（只提醒，不拦；一个案子最多 60 页，一天最多 `JEV_PAGES_DAILY` 600 页；损坏照片不送）；它不在启动时打印，要看这台机器的环境变量。
- 暂停全部 Merimen 工作：停掉 worker，排队的任务会等。撤回一个坏的脚本或规则：在 `main` 上 revert 那个 commit，再重启 worker，重启后的第一个任务一定先拉 `main`。不重启的话要等下一次拉取：有脚本在跑时不拉，离上次拉取超过 2 小时才会等它们跑完再拉。`case_events` 里的 `Rules: <commit>` 写明那个任务跑的是哪个版本。worker 自己的 Python 代码要重启才换；还没重启时，这一行后面会多一句 `[the worker's own code is still <commit> until the worker is restarted]`。
- 装一台新机器：
  1. 把 repo clone 到 `~/apc-worker/mrm`，worker 的环境变量设 `RULES_DIR=~/apc-worker/mrm`（不设就不会自己拉 `main`，改好的规则到不了这台机器），跑 `HOME=~/apc-worker/home bash worker/mac_host/setup.sh`，每一项都 OK 才继续。
  2. `WORKER_ACCOUNTS`（worker 在哪个 Chrome 登录）和 `MRM_PORT_ACCOUNTS`（脚本在哪个 Chrome 干活）写同一个端口，用 9322 或更大；9222 到 9225 是 owner 自己的窗口。
  3. launchd：`KeepAlive` 开，`ExitTimeOut` 至少 130 秒，`HOME` 设成 `/Users/登录用户名/apc-worker/home`（要写完整路径，launchd 不认识 `~`）。Mac 不能睡眠或登出。`HOME` 没设、或者不是这个文件夹时，worker 拒绝启动（脚本会用错 `~/mrm-bot`）。
  4. 设 `WORKER_ALERT_EMAIL`、`RESEND_API_KEY`、`EMAIL_FROM`；没有它们就一封提醒邮件也不会发。寄到 `WORKER_ALERT_EMAIL` 的：案子停下来等我们处理（同一轮找到的合成一封）、Claude 没有额度、规则一直拉不下来、同一辆车等别家公司超过 4 小时、一家公司没有自己的 Chrome、一家公司的 Chrome 10 分钟没有回应（worker 不会自己关掉卡住的 Chrome）、一个刚保存的 Merimen 登录等了 10 分钟还核对不了、被登出后 worker 自己重新登录 10 分钟还不成功、一个案子 6 小时内被 Merimen 登出 8 次。邮件服务不收信时，日志里有一行 `mail not sent`。
  5. 看 worker 启动时的头几行：每个开关它读成什么都会打印，写错的会有一行 WARNING。
  6. 先演练一个案件（`MERIMEN_DRYRUN=on`，什么都不保存），再真的跑一个 owner 指定的案件，看过没问题才让全部案件跑。

### 放行一个停在「等我们看一看」的案子

这种案子可能已经在 Merimen 里了：按过 Next 却没有结果，或同一辆车有别的案子。任务已经失败，不会自己再看，网站上也没有按钮。先在 Merimen 按车牌搜；没设 Adjuster 的案子不在个人工作清单（worklist）里，要在全公司的案件里找。
- 真的没有：① 在 Mac mini 上删掉挡住它的 `create_submitted_<车牌>` 和 `create_next_<车牌>`（在该案子的批次文件夹里；时间线说是「another website case」时，在那一个案子的文件夹里）；② 在 `case_events` 里给该案子插一行 `step = 'create_cleared'`（网站的「Merimen 里可能已有案子」提示和删除规则看这一行）。
- 找到了，而且是这个案子自己按 Next 建的（时间线没有说「another website case」或「another Merimen case」）：把它的两个号码写进该案子的 `merimen_caseid` 和 `merimen_extid`。只写一个，脚本不认，会再停一次。
- 找到了，但时间线说「another website case」（另一个网站案子建的）或「another Merimen case of this plate is open already」（有人在 Merimen 手动建的，或这台机器不认得的旧案子）：**绝不要把号码写进这个案子**，不然这个案子的报告、文件、照片和零件会盖到那个案子上。那个网站案子自己也停着的话，号码写进那个案子。再按 playbook 02「Same car already in Merimen」比较两个案子的对方车牌：一样 = 同一个案子，不要放回任务；不一样 = 新案子：在这个案子的批次文件夹里建一个文件 `create_ok_<车牌>`，里面写那个旧案子的号码（有几个就写几个，用空格隔开），再放回任务。没写进去的号码，脚本还是会停。（换过机器、批次文件夹没了的时候，那个旧案子也可能就是这个案子自己建的：资料一样就照上一条做。）
- 除了「一样 = 同一个案子」，最后都要把停下的任务放回去，不要插新的任务：用下一节的命令，写上这个案子的编号。用不了那台机器时，在 Neon 的 SQL 窗口跑下面两句；直接写数据库不会叫醒在睡的 worker（门铃），所以写完重启 worker，或在网站上做一个会保存的动作：
  ```sql
  UPDATE jobs SET state='queued', attempts=1, locked_by=NULL, locked_at=NULL, not_before=now()
    WHERE state='failed' AND id=(SELECT max(id) FROM jobs WHERE case_id='<案件编号>' AND step='phase_a');
  UPDATE cases SET status='phase_a' WHERE id='<案件编号>' AND status='waiting_user';
  ```

### 修好我们这边的毛病以后，把停下的案子一次全部重新开始

停下的案子不会自己再开始；网站上的「再试一次」一次只能按一个案子，而且只有那家公司的人看得到。所以毛病修好、worker 已经用新程序跑起来之后，在 Mac mini 的 `~/apc-worker/mrm/worker` 文件夹里跑下面的命令，用 worker 自己的那一套环境变量（launchd 服务 `com.apc.worker` 的；至少要有 `DATABASE_URL`、`DB_TRANSPORT` 和 `R2_*`）：

- `python -m autopilot_worker.again`：只列出停下的案子和原因，什么都不改。先看这张单。
- `python -m autopilot_worker.again ours`：把停在「我们这边」的案子全部放回去，worker 马上被叫醒。
- `python -m autopilot_worker.again workshop`（或 `names`）：把「Merimen 没有这个工坊」（或 Manager / Adjuster）的案子放回去。这种本来是等用户改名字的，只有确定是我们的程序查错了，才用这个。
- `python -m autopilot_worker.again <案件编号> …`：只放回这几个案子。单子上写 `check` 的（Merimen 里可能已经有同一辆车的案子）只能这样放，而且要先照上一节查过。

写错一个字或一个编号，就一个案子都不会放回去。文件读不成功的案子（案件状态是 `failed`）不在这张单上：那一步在网站上跑，用户自己按「重新读取」。

（以下是较早的说明。）

网站仍然负责登录、上传和读文件。这台机器负责：从 Neon 领取 `jobs`、从私有 Blob 取文件、用店里的 DINOv2 模型给照片起名、在本机 Chrome 里登录 Merimen 并做 Phase A / Phase B。Browserbase 的代码还在，`WORKER_UI` 不打开时网站仍走原来的窗口。

## 登录和密码

用户在网站「案件」页的资料卡保存 Merimen 用户名和密码（登录失败时按「修复登录」打开同一张卡），保存前要先签好授权书（计划 #330）。网站的 `EXT_CONNECT` 不影响保存；`/connection` 是旧页面，那里没有登录表单。

密码用 AES-256-GCM 信封加密。主密钥是环境变量 `MERIMEN_CRED_KEY`（32 字节的 base64）。每个机构一把数据密钥，由主密钥包起来。密码不会写进日志，也不会回到浏览器。审计表只记动作（save、delete、login_ok、login_bad_credentials），不记密码。

保存时的检查：Worker 只在 `MERIMEN_LOGIN=on` 时向 Merimen 提交登录。密码不对、账号已锁定、要验证码：试一次就停，等用户重新保存。只有读不到 Merimen 的回复时 worker 才自己再试：同一个保存的密码最多打 3 次（马上、1 分钟后、再过 20 分钟），第三次还读不到才请用户重新保存（自动重新登录另有自己的规则，见下一节）。Merimen 多次失败会锁定账号（locktime=15）。页面结果只有四种：成功、用户名或密码不对、账号已锁定、需要验证码。

### 自动重新登录（`MERIMEN_RELOGIN=on`，计划 #133）

只要 Chrome 回答了但没有任何标签页登录着 Merimen（例如 worker 或 Chrome 重启后，或 Merimen 把会话踢回登录页）（没有 `/claims/…` 加 `CFID` 和 `RID` 的页面），worker 就用用户在网站上保存的登录**自己**再登录一次。没有人需要手动登录（开关打开、而且 worker 能读到 `MERIMEN_CRED_KEY` 时，worker 不再写「请手动登录」的 `NEED_LOGIN` 提示，开关打开前留下的旧提示也会在 Chrome 没登录或调试口不回应时被删掉；`WORKER_STATE` 不要设成 `~/mrm-bot/state`，否则会删掉 mrm-bot 自己的同名提示；开关打开后它又出现，就去查 `MERIMEN_LOGIN=on` 和 `MERIMEN_CRED_KEY`（没设或格式不对都会这样）。默认关；还要 `MERIMEN_LOGIN=on`。代码在 `relogin.py` 和 `cdp.mjs login --relogin`。

- 只在 worker **自己新开的一个标签页**里打字（打开 `https://www.merimen.com.my/claims/index.cfm?skip_browsertest=1`，不带这个参数时新标签页只会看到浏览器检测页、没有登录框），别的标签页不导航、不打字、不关（唯一例外：打开自己的标签页失败时，会关掉这期间新出现、地址正好是起始页的那个标签页）。没登录成功（成功或已登录着都会留下）就把自己的标签页关掉（但绝不关最后一个标签页，那会关掉 Chrome 窗口）；超时被杀时 worker 按标签页 id 关掉它。上次成功留下的自己的标签页，下次重试前如果已经退出登录（仍是 Merimen `/claims/` 页面）会被关掉（它的 id 记在 state 目录的 `relogin_own_tabs.json`，重启后也认得；是最后一个标签页时不关）。
- 只有保存的登录是 `ok` 且没被封、机构的 gate 是 ready（设置 + 同意书）、`EXT_CONNECT=on`、这个机构在 `WORKER_ACCOUNTS` / `WORKER_ORG_ACCOUNTS` 里有账号和端口、worker 能读到 `MERIMEN_CRED_KEY`（密钥不对时照样会试，每 60 秒写一对 `relogin_try` + `relogin_key_mismatch`，什么都不打）、`worker_sessions` 里这个机构的行是 `wanted='start'`（用户停掉的机构不会试）、Chrome 回答、0 个已登录标签页时才会试。机构映射到 9222（旧的默认值；生产上的自动化 Chrome 用 9322 起的端口，9222 是 owner 自己的 Chrome）时也照样在 9222 那个 Chrome 里试：只用自己新开的标签页，不关窗口；所以不要再在那个窗口里跑 `relogin.mjs` 或手动输密码，那些失败不算在 worker 的限制里。每个 tick 最多一次真正的尝试；被拒的机构把机会让给下一个。
- 限制（2026-12-15 老板：被踢出后立刻重新登录，没有上限，一直试到成功）：没有冷却、没有每日次数上限、没有「没有明确回复」的封锁、没有连续放回的限制。唯一的等待：3 分钟内刚打过字、还没写下结果行的那一次（比如 worker 在打字后被杀死），会让下一次预约等一等，避免把可能被拒的密码立刻再打一遍。每次尝试之间 loop 至少隔 5 秒；打不了字的情况（密钥不对、保存的登录读不出来）隔 60 秒再问。
- 没有明确回复：写下 `relogin_typed` + `relogin_unclear`，不封、不停，下一个 tick 再试。密钥不对时什么都不打，只写那一对审计行。
- 连续 10 分钟登不进去（连不到 Chrome、Merimen 没有显示登录页、密钥不对、没有明确回复）：worker 照样一直试，另外寄一封邮件到 `WORKER_ALERT_EMAIL` 写明原因；`worker_sessions` 改成 `waiting_chrome` + `login_fails`，这家公司排着的案子写「等待中：我们正在修工作电脑」，也不再挡住别家公司同一辆车的案子。登录成功就结束；Merimen 拒绝了保存的登录也结束，那时轮到用户重新保存（下面两条）。
- **自动重新登录只要开过一次，就绝不要手动用 SQL 把保存时检查重新排队**（`verify_state='queued'`），关掉回退以后也一样：那会在所有限制之外再打一次密码（第一次没读到结果之后，登录行还是 `ok`）。要重试就让用户在网站上重新保存登录。
- 密码不对 / 账号锁定：和保存时一样封住、暂停、发邮件，之后再也不打字，直到用户重新保存。锁定时邮件请用户先等 Merimen 解锁再保存。只有这次运行时登录还是 `ok`、而且还是这次打的那个密码（`password_nonce` 没变）才会改（用户刚好重新保存了就不动）。
- 要验证码：不写 `otp`（网页会显示一个已经没人接的验证码框），写 `unknown` + 封住 + 暂停（和保存时的 unknown 一样），审计 `relogin_otp`，发一封邮件请用户先确认登录在 Merimen 能用，再重新保存。
- 子进程只拿一小份环境变量（没有 `MERIMEN_CRED_KEY`、`DATABASE_URL`）。日志只有固定的词，没有地址、页面文字、用户名或密码。
- **任务做到一半被登出**（2026-11-28，2026-12-22 更新）：Phase A / Phase B 没做完时，看这次任务里有没有某一步打开的页面出现了登录表单（`login_seen`），再看一次 Chrome（有没有已登录的 claims 地址；带登录标记的标签页是不是全都显示密码框）。被登出了，任务放回队列，**不占重试次数**（`attempts` 退回一次），时间线写一行 `Merimen logged out during …`，`worker_sessions` 改成 `expired`，worker 马上重新登录，一直试到成功（没有上限，2026-12-15）。每次都登得进去、但同一个案子 6 小时内被登出 8 次，就寄一封邮件到 `WORKER_ALERT_EMAIL`（一个案子一封），案子照样继续试。只在 `MERIMEN_RELOGIN` 打开时这样做；保存的登录用不了（被拒、被锁、要验证码）时任务不再放回，网站请用户重新保存登录。
  - 登录回来后任务从停下的地方接着做：文件只补传 Merimen 没有的；Phase A 的照片只在 Merimen 里正好是清单开头那几张（读两次都一样）时补传剩下的，其它情况留给 Phase B；Phase B 的照片按 `<batch>/oldplan_<P>.json` 的记录接着做；案件已经建好的绝不再建。
  - 机构的登出标记还在时（重新登录还没成功），它的 Merimen 步骤不会被领走，案件排队等着；标记没有期限，只在重新登录成功、或保存的登录用不了时才消失。最近一次 Phase A 还在排队、在跑、或者在等用户时，按「完成」不会开始 Phase B；只差照片的 Phase A 不挡。
  - 有好几个已登录标签页、没有一个是 worker 自己的：不猜，stderr 写 `session_lost: several_tabs`，关掉多余的 Merimen 标签页（不要关窗口）。重新登录后有两个带登录标记的标签页时，用 worker 自己重新登录的那个（id 在 state 目录的 `relogin_own_tabs.json`，重启后也认得）。stderr 里固定措辞的行是 `session_lost: put_back`（放回），后面带 `org=<6 位哈希>`（每个机构每种每小时最多一行）。
  - 多个机构时每个机构要有自己的 `WORKER_ACCOUNTS` 条目和 `WORKER_ORG_ACCOUNTS`，共用一个 Chrome profile 时一个机构的重新登录会被另一个机构的任务用到。代码在 `loop.check_session_after`。
- 一个机构只能由一个 worker 进程负责（别给同一个机构再开一个 worker），否则保存时检查和自动重新登录之间没有先后保证。
- 回退：`MERIMEN_RELOGIN=off` 再重启 worker。注意这会连自动重新登录一起关掉：下次被登出后这个机构停在 `waiting_login`，任务不会被领取，而按 owner 规定没人手动登录，案件会一直等到开关重新打开，所以只在要紧急停掉所有自动登录、并且 owner 同意时用。只想撤回「做到一半被登出」那部分（PR #147），就 revert 那个 PR，自动重新登录照旧开着。回退以后上面那条 SQL 禁令仍然有效；已写下的封锁（blocked）、暂停和审计记录也都保留。

核对保存的登录的规则（`cdp.mjs login` + `login_flow.py`，由 `loop.verify_once` 调用）：

- 先看已经打开的第一个 Merimen 标签页，不导航它。它没有登录框时（`MERIMEN_RELOGIN=on`），改在 worker 自己新开的标签页里打，规则和自动重新登录的标签页一样。登录成功的标签页留着。
- **换成另一个 Merimen 用户**：保存的用户名和 worker 上一次在这个机构的 Chrome 里登录成功的不一样时，打开着的标签页可能还是旧账号，所以不看它，直接在自己的标签页里打；成功后把旧账号的已登录标签页关掉，脚本就不会用到旧账号的会话。上一次的用户名只存一个用 `MERIMEN_CRED_KEY` 算的哈希（state 目录的 `session_user.json`），不存名字；还没有记录时，照旧接受已经登录着的会话。
- 只在 Merimen 自己的登录页上打字。登录页的判定（全部满足才算）：标签页的 origin 正好是 `https://www.merimen.com.my`（解析整个地址，不看地址里有没有这几个字）；页面**不是**已登录页（已登录页 = `/claims/…` 加 `CFID` 和 `RID`，和别处用的是同一条规则）；页面上**恰好一个**可见的密码框；**同一个 form 里**恰好一个可见的用户名文本框和一个可见的登录按钮。隐藏的 input 永远不当按钮。少一样就什么都不打，结果是 `not_login_page`。已登录页上的密码框（例如改密码页）不会被填。绝不点 Logout。
- `session_live`：Chrome 里已经登录着 Merimen（已登录页，没有任何密码框），而且不是上面说的旧账号。什么都不打，核对按「成功」结束（`verify_state = 'ok'`，不封、不发邮件、不算一次尝试），审计表写一行 `login_session_live`。
  注意：这种情况下**保存的密码没有被验证过**，只说明这台机器的 Chrome 现在是登录着的。
- 提交之后只读不动（不点、不打字），每秒看一次，最多约 15 秒，等地址或页面变了再判断；「Continue Session」之类的页面上什么都不点。等完还看不明白就是 `unknown`。
- 脚本整体限时 90 秒。超时后先杀掉脚本，再把它已经写出的内容全部读完再判断；超时后读不到输出一律当 `unknown`（没有明确回复，算打过一次）。
- 脚本在打字**之前**先写一行 `{"submitted": true}`。之后任何失败（读不到结果、超时、脚本崩溃）一律是「没有明确回复」，算打过一次：
  - 第一次、第二次：核对放回 `queued`，次数留着（`login_attempts`），审计写 `login_unclear`，不封、不暂停、不发邮件。隔 1 分钟、20 分钟再试（`login_page.VERIFY_WAITS`；20 分钟比 Merimen 的锁定时间长）。再试时 Chrome 里已经登录着，就什么都不打、直接通过。门铃模式下 worker 会为这两次自己醒来。
  - 第三次：`verify_state = 'unknown'`、`blocked = true`、该机构的 Merimen job 暂停、案子进 `waiting_user`，等用户重新保存登录。时间线和邮件写的是「Merimen 没有明确回复」，不说密码不对。
- 「什么都没打」的情况会把核对放回 `queued`（这一次不算，之前打过的照算；不封、不暂停、不发邮件给用户）：
  - `key_mismatch`：保存的登录用这台 worker 的 `MERIMEN_CRED_KEY` 解不开（网站和 worker 的密钥不一样，或那一行坏了）。**要修的是密钥，不是用户的密码。**
  - `not_login_page`：Merimen 没有显示登录页（开了自动重新登录时，worker 自己的标签页里也没有），也不是 `session_live`。
  - `offline`：Chrome 的调试口连不上，或脚本在提交之前就停了。固定账号（`WORKER_ACCOUNTS`）的 Chrome 没有开着时，worker 就把它打开，过几秒再核对。
  - `no_account`：这个机构在这台 worker 上没有对应的 Chrome 配置（`WORKER_ACCOUNTS`）。核对只用该机构自己那份配置的调试口，不会借用第一份。
  - `shared_chrome` / `holder_unknown`：那个 Chrome 里是另一个机构的登录 / 数据库没有回答是谁的（多槽模式）。
  - `steps_running`：这个机构还有 Merimen 步骤或脚本在跑；新登录会把它踢出去，所以等它跑完（核对排着时不会领它的新步骤）。
  - `chrome_starting` / `chrome_full` / `chrome_start_failed` / `chrome_scripts_old` / `chrome_not_known`：自动开的 Chrome（`WORKER_CHROME_AUTO=on`）还没有起来，用 `chrome_ports` 给它的那个词：正在开、位子满了、开不起来、`~/mrm-bot` 里的脚本太旧、这一轮读不到。它们有自己的邮件，不走下面那封「核对不了」。
  - `other_account_live`：换了用户，但 Merimen 在新标签页里仍显示旧账号登录着。
- 被放回的核对不会每 2 秒再领一次：同一机构先等 2 秒，每次加倍，最长 60 秒（只记在进程里），其它机构不受影响。原因在 stderr 打一行，并在 `merimen_cred_audit` 写一行 `login_released_<原因>`；同一原因只写一次，不是每个 tick 一行。状态先单独改回 `queued`，审计行之后另写：审计写不进去（例如缺权限）只在 stderr 打一行错误类名，核对照样放回；`login_session_live` 也一样。查法：`SELECT org_id, action, at FROM merimen_cred_audit WHERE action LIKE 'login_released_%' ORDER BY at DESC LIMIT 20;`
- 一个核对因为我们这边的原因（`offline`、`not_login_page`、`key_mismatch`、`holder_unknown`、`other_account_live`）连续放回 10 分钟，就寄一封邮件到 `WORKER_ALERT_EMAIL`，写明原因；用户不用做事，worker 照样一直试。`no_account` / `shared_chrome` 有自己的「没有 Chrome」邮件。
- 用户看到的：第一次核对还没通过的机构，核对连续放回 10 分钟以后（不管哪个原因；`chrome_starting` 和 `steps_running` 除外，它们自己会结束），它排着的案子写「等待中：我们正在修工作电脑」；位子满了（`chrome_full`）写「排队中」。网站从上面的审计行算（`web/src/lib/ext/chrome-wait.ts` 的 `checkWaitOf`），所以改这些词时两边一起改。

之后某个案子登录失败（例如用户在 Merimen 改了密码）：该机构的登录标成无效，Phase A / B / checks 暂停，案子状态改为 `waiting_user`，时间线写中英两句。网站在「案件」页（横幅，按钮「修复登录」）和案子页用当前语言说明。用户重新保存并且核对成功后，暂停的 job 自动回到 `queued`。可选：配置了 `RESEND_API_KEY` 和 `EMAIL_FROM` 时发一封双语邮件，正文里没有密码。

## 数据库连接（`DB_TRANSPORT`）

默认 `DB_TRANSPORT=http`：worker 用 Neon 的 SQL-over-HTTPS（`POST https://<主机>/sql`，请求头 `Neon-Connection-String`），不需要出站 5432 端口，也不用 WebSocket。`DB_TRANSPORT=tcp` 改回普通 psycopg 连接（要能连 5432；连接超时 30 秒，并开 TCP keepalive，Neon 没回应时约 1 分钟报 `DbError`，不会卡 2 小时）。`DATABASE_URL` 两种方式都一样；角色用 `autopilot_worker`。

HTTP 方式下没有长连接，所以：领取 job 是**一条** `UPDATE … WHERE id = (SELECT … FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING …`，多个 worker 进程不会领到同一个 job。一次结果的多条写入走一个事务（一次 HTTPS 请求）。只有 `SELECT` 在网络中断时会自动重试，写入不会盲目重发。

租约：领到 job 的 worker 每 `JOB_LEASE_SECONDS`/3 秒续一次 `locked_at`（默认租约 900 秒）。租约过期仍是 `running` 的 job 会被放回队列，等待和次数上限跟下面的「稍后再试」一样（2026-12-22）。只有持有者能续约。

## 进度截图（`WORKER_UI=on` 才开）

每个里程碑从 Merimen 那个标签页截一张 JPEG（质量 70，宽度最多 1280，用 Playwright 连本机 Chrome 的调试口）：登录已验证、案件已打开、照片已命名、文件已上传、案件完成，另加任何失败一张。规则：

- 只在登录成功之后截。页面上有密码框，或地址不是已登录的 `/claims/…?CFID&RID`，就不截（登录页永远不截）。
- 只存私有 Vercel Blob：`screenshots/{userId}/{caseId}/{step}-{时间}.jpg`，不生成公开链接。`userId` 是提交这个案子的用户（`cases.created_by`），没有提交者就不存。
- 演练（没有真的写 Merimen）不会声称“案件已打开”等里程碑；只有真的保存了才记。登录已验证在 Phase A 开始前截。
- 截图失败不会让 job 失败。
- 保留期 `SCREENSHOT_RETENTION_DAYS`（默认 90）：worker 每小时清理一次，先删 Blob，再把 `deleted_at` 写上。没有 SQL DELETE；删不掉的 Blob 下次再试。
- 网站案子页的“进度截图”只给提交者看。读取走登录后的 `/api/cases/<id>/screenshots`，检查“查看者 = 案件提交者”，再从私有 Blob 转出图片；同机构的其他用户和其他机构一律 404。
- 依赖：`playwright`（只用来连已有的 Chrome，不下载浏览器）和 `pillow`。

## 队列

领取见上一节。同一机构同时运行的 job 数量由 `ORG_CONCURRENCY` 限制（不设时等于 `WORKER_SLOTS`）。密码错误不退避、不重试。队列没有上限。

### 同时做几单（`WORKER_SLOTS`，计划 #150）

- `WORKER_SLOTS=1`（默认）：一次一单，和以前一样（主要不同点：按案子上传顺序领；同一案子不同时跑两个 job；启动时关掉上次开槽位留下的步骤标签页；记下的步骤标签页不算会话标签页；同一个 state 文件夹或同一个 Chrome 上已有 worker 在跑时拒绝启动；打开写入且 `ORG_CONCURRENCY` 大于 1 时拒绝启动；会话同步找已登录地址时不算记下的步骤标签页；worker 自己启动的 Chrome 带三个后台不降速参数；保存的登录被判错误时只暂停排队中的 job）。`2` 到 `200`（生产用 20）：一个 worker 进程同时跑这么多 job，每个 job 一个线程，自己的 Playwright 连接，每个 Merimen 步骤开自己的标签页（playbook 00「one tab per case」）。
- 顺序：**先上传的案子先做**，包括它后面的步骤（`ORDER BY cases.created_at, cases.id, jobs.created_at, jobs.id`）。用户 1 先上传，用户 1 的案子先占满空位；用户 2 的照片模型可以用剩下的空位。
- 同一个案子永远不会同时跑两个 job。
- 一个 Chrome 只装一个 Merimen 登录（只在开槽位时检查）：几个有 Merimen 登录的机构共用同一个 Chrome 端口时，只有拥有它的机构能跑 Merimen 步骤：现在正有 Merimen 步骤在跑的机构优先（跑着的时候归属不会换，就算它保存的登录在这期间被锁、或者会话行丢了端口也一样），都没有或都有时，第一个（未删除）案子最早的那个（还没有案子的排最后，时间一样按机构 id；做完的案子也算，所以实际上第一个机构一直拥有）；别的机构不会被自动登录到这个 Chrome（会话 `waiting_login`，detail `shared_chrome`），登录检查也跳过它（不输入密码、不算一次尝试；只要这个 Chrome 上已经有别的机构，不管谁拥有，新保存的登录都不在这里检查，免得碰上别人还活着的会话就算通过；别的机构的会话行还没写端口时（刚启动，端口在登录检查之后才写），只要配置会把它放到这个 Chrome（只有这一个 Chrome，或者 `WORKER_ORG_ACCOUNTS` 把它对到这个端口）就算在这个 Chrome 上，等它有了端口再说；用别的 Chrome 的机构不会挡住这里；领 job 和会话同步对「没有端口但有 Merimen 步骤在跑」的机构也用同一条配置规则）；会话已停止（stopped）的机构会话行还留着旧端口，但只在它还有 Merimen 步骤在跑时才算在这个 Chrome 上，跑完就把 Chrome 让出来），它的 Merimen 步骤一直排队，直到它有自己的 Chrome 配置（`WORKER_ACCOUNTS` + `WORKER_ORG_ACCOUNTS`）。不会把一个用户的案子写进另一个用户的 Merimen 账号。
- 建新案子（Phase A 第 1 步，约 1 分钟）一次只建一个：一个案子还在建的时候不领另一个还没有 Merimen 案号的 Phase A（不占槽位干等）；它建完（锁放开）就可以领下一个，它自己的 Adjuster Report、文件、照片接着和下一个建案同时跑。已经有案号的 Phase A（从报告开始重跑）不排这个队。万一撞上锁，最多等 10 分钟，然后放回队列 60 秒后再试（Merimen 里什么都还没做；不算一次尝试，案子的 error 和状态不变，也不算登出，时间线只写「Waiting for another case to be created in Merimen first」）。
- 这个进程还在跑的 job，租约过期（比如数据库断开超过 15 分钟）也不会被放回队列或改成 `failed`：放回租约的那一步跳过它们，正在跑的线程继续续租。保存的登录被判为错误时，只暂停这个机构排队中的 job，不暂停正在跑的（它按自己的结果收尾；登录被锁期间本来就领不到 Merimen 步骤），不然恢复后会再跑一次。同一个 job 也不会在一个进程里同时跑两次：它的槽位已经写完结果、还在关标签页时又被领到，就马上放回队列（30 秒后，不算一次尝试）。
- 每个 job 的标签页只能打开它自己的 Merimen 案子：地址里的 `caseid=`（文件、照片、Relabel/Reorder 页面是 `fuseaction=dsp_doc…` 加 `objid=`）不是这个案子的（已存的案号，或者建案时刚记下的案号），步骤在打开之前就停下；点击、表单提交或跳转落到别的案子上，这个标签页的下一个页面级动作（`page.click`、`page.locator(...)`、等待）就停下；步骤手里已经拿着的 locator 或弹出窗口里的动作会先做完再停。标签页和它的弹出窗口每次跳转都会被看着：落到别的案子上，就算步骤之后报了普通错误（超时），job 也按 `case_mismatch` 结束，不会重试。stderr 写一行 `slot-N job <id> case_mismatch`，job 改为 `failed`，案子 `waiting_user`、error `case_mismatch`，等人看（适配器里的 `except Exception` 吞不掉它）。还没有案号的建案步骤不检查。
- 卡住的任务（egm r24）：一个 job 跑过 `WORKER_JOB_MAX_SECONDS` 时，它自己的续租线程会打一行 `job ID STEP still running after LIMIT s (lease thread)`，一个槽和多个槽都有，主循环卡住时也有；每次运行只打一次，不会停掉这个 job。
- 谁的登录在这个 Chrome 里（egm r17，`WORKER_SLOTS` > 1）：worker 在状态文件夹的 `chrome_holder.json` 里记下每个端口当前登录的是哪个用户（第一个在那里被看到已登录、并且可以跑的用户）。记录是别的用户时，这个端口上的用户不算已连接、不重新登录、不检查新登录（`shared_chrome`），就算它现在是 Chrome 的主人也一样。记录一旦写下，worker 不会自己清掉（egm r20）：标签页的地址不能证明 Chrome 里没有还活着的登录（比如一个关不掉的步骤标签页，或者地址里没有登录标记的页面）。要把一个 Chrome 换给别的用户，就给在这个 Chrome 上等待的每个用户各配一个新的、空的 Chrome profile（`WORKER_ACCOUNTS` + `WORKER_ORG_ACCOUNTS`），旧端口多个槽时不再用。删掉一个用户的会话记录或保存的登录不算办法：它的登录可能还在这个 Chrome 里（egm r22）。没有记录时，只有在没有别的用户可能登录过这个 Chrome（没有别的用户有会话记录或保存的登录、并且对应到这个端口）时才写记录；否则这个端口上谁都不算已连接、不重新登录、不检查新登录（`shared_chrome`），先保证不会写进别人的账号。会话记录里还写着这个端口的用户也算（配置改过之后也一样，egm r21）。这一轮读不到数据库、不知道能不能用这个 Chrome 时，这个用户的状态写成未连接（`chrome_not_known`），不会因为上一轮的“已连接”而被派到 Merimen 步骤。1 个槽时删不掉 `chrome_holder.json`，每一轮都会再试，删不掉期间日志每小时最多再写一次 `chrome holder file not removed`；上线步骤 3 每次开槽前先确认这个文件已经不在。`WORKER_SLOTS=1` 时这个记录不更新，所以 1 个槽的 worker 第一轮就把文件删掉；以后再开多个槽，会像第一次启动一样重新记录。
- 保险丝（egm r16）：这个进程里第一次出现 `case_mismatch` 或 `home_tab_write` 之后，worker 不再领任何 Merimen 步骤（领 job 时当作 `EXT_CONNECT` 关），stderr 写一次 `merimen fuse: <原因>`，直到有人重启 worker。别的 job 正在跑的步骤会跑完。步骤自己驱动的弹出窗口（上传文件、Relabel/Reorder 页面）在选文件、开始上传、改名和保存之前都会再查一次地址。
- Relabel/Reorder 页面整个进程一次只开一个（`merimen_photos.RELABEL_LOCK`）：同时开的改名窗口会互相关掉对方的弹窗（手工流程 batch 8 出过）。读照片、上传不受影响。这个页面的弹出窗口一拿到就记下它的标签页 id（上传文件的弹窗、建案时找工作坊的弹窗也一样），所以中途停掉 worker 也不会留下一个认不出的标签页。
- 主标签页只读（白名单）：步骤只能读 `url`、`is_closed`，以及用 `context.new_page()` 开自己的标签页；其它一切（goto、click、locator、keyboard、frames、`context.pages`、`context.close` …）都报 `home_tab_write`，job 改为 `failed`，案子 `waiting_user`，等人看。
- 会话标签页：开槽位时，记下的步骤标签页和由它们一层层弹出的窗口不算；其它标签页都算（人从主标签页点开的弹出窗口也算，两个就是 `several_tabs`）。`WORKER_SLOTS=1` 时弹出窗口照旧算标签页。只剩步骤标签页 = 已登出。步骤标签页弹出的窗口（和它们再弹出的）都记在这个 job 名下，job 结束时一起关掉，步骤自己先关了标签页也一样；它们的 id 在步骤下一次用标签页时读出来，也写进 `step_tabs.json`（worker 被 kill 也不会留下一个被当成主标签页的弹出窗口）。
- 有 Merimen 步骤在跑的机构也照样跑 worker 自己的 keepalive（`cdp.mjs continue`；review r26：以前不跑，20 槽时会话在跑到一半被登出）。它只按看得见的「Continue Session」按钮，点到步骤标签页上也无害。`~/mrm-bot/keepalive.mjs`（CLAUDE.md：必须一直开着）也只按看得见的「Continue Session」按钮，点到步骤标签页上也只是保持会话，不会把标签页带去别的地方，照旧开着。
- 开槽位时每个 job 在 stdout 写两行：`slot-N job <id> <step> start <时间>` 和 `slot-N job <id> <step> end <时间> after <秒> s`，试运行看两个案子是否同时在跑就看这两行。
- 截图（开槽位）：只截 job 自己还开着的标签页（显示的就是这个案子）；没有开着的、或者这个 job 的标签页跳到过别的案子，就不截，stderr 写一行 `screenshot skipped`。从不截主标签页、从不截别的 job 的标签页。
- 照片模型（DINOv2 在 CPU 上）一次只跑一个。
- job 里发现 Merimen 登出：这个机构不再领新的 Merimen 步骤，等重新登录；重新登录等这个机构正在跑的 Merimen 步骤结束（默认不等；`RELOGIN_BUSY_WAIT` 设了秒数才等，`session_lost: relogin_waits_for_jobs`）；某一轮看到会话自己恢复了、步骤都结束了、或者重新登录成功，这次等待就作废（某一轮没连上这个 Chrome、gate 一时没准备好、读数据库失败，等待照样算下去，不会重新开始），下次登出重新等 10 分钟；等完之后一次没登上的尝试（放回等）不会重新开始 10 分钟，下一轮可以再试。几个 job 同时撞到同一次登出（第一次算的 12 分钟内，即长脚本的最长耗时、中间没有成功的重新登录）只算一次登出。
- 一个 job 跑超过 `WORKER_JOB_MAX_SECONDS`（默认 30 分钟，最少 600 秒）：只在 stderr 写一行提醒（`slot job … still running after <上限> s`，写的是上限，不是已经跑了多久；APC bot 每小时 grep 一次），它继续占着自己的槽位和租约，不会被切断、也不会被再跑一次（Merimen 里的步骤可能会做两次）。其它槽位照常干活。领一次 job 超过 2 秒，stderr 写一行 `slow claim <秒数> s`（排队的 job 越多领得越慢，比数据库超时早很多就能看到，也在每小时的 grep 里）。job 结束时关自己的标签页，但绝不关 Chrome 的最后一个标签页（关了整个窗口就没了）：那个标签页留着、继续记着，下次启动时它不是最后一个了再关。卡住的是建案（`phase_a`，案子还没有 Merimen 案号）时，新的建案都会等它：没有别的 job 在建案时重启 worker；重启是安全的（「按过 Next」标记会让重跑停下等人，不会建第二个）。
- 从日志里的 job id 找到案子（只在 Neon 里查，日志不写案子和机构）：`SELECT j.id, j.step, c.id AS case_id, c.org_id, c.plate FROM jobs j JOIN cases c ON c.id = j.case_id WHERE j.id = <job id>;`
- driver 的每个属性都要写进 `pool.SHARED`（所有槽位共用，线程安全）或 `pool.PER_JOB`（每个 job 重新设置）；有新属性没写进去，测试会失败。
- 停止（SIGTERM）：不再领新 job（收到信号时正在领的那个也马上放回队列，不开始），正在跑的批次脚本（连同它们的 node 脚本）马上被结束（SIGTERM，2 秒后 SIGKILL），它们的任务把自己放回队列、不占次数；任务写结果的时间最多 `WORKER_STOP_SECONDS`（默认 80 秒，最多 85 秒，从收到信号算起），到时还没写完的由 worker 放回队列、也不占次数（最多再花 20 秒；来不及放回的等下次启动或租约 900 秒到期），再跑时从已经保存的地方接着做（建案靠「按过 Next」标记，绝不建第二个；报告重新填；文件和照片跳过 Merimen 已有的；读不到文件清单就不再传、案件写一条提醒，照片缺的留给 Phase B 补，都不会传两次）。停止信号如果在重新登录或登录检查那一步（通常最多约 70 秒，卡住时 90 秒被杀，再加最多 15 秒读输出）里到，要等那一步做完才算，所以可能超过 85 秒，管进程的工具会直接 kill，结果一样是切断。Phase A 要几分钟，所以想不切断，就在每个槽位日志最后一行都是 `end` 时再重启。管进程的工具给的停止时间要比它长：mrm-worker.service 设了 130 秒（只开一个槽位时，停止会等正在做的重新登录或登录检查写完结果再停，不会把登录卡住）；systemd 默认 90 秒不够；pm2 要加 `--kill-timeout 90000`；`kill` 只发 TERM，然后等 90 秒再看。
- 每个槽位多一个 Playwright 连接（node 进程）和一个 Chrome 标签页。先开 2，看机器内存（Chrome + worker 的 RSS）再开 3；代码上限 200，生产是 20。启动时 stdout 打印 `worker slots: N, jobs per org: M`；env 里只要有写了数字的 `ORG_CONCURRENCY` 这一行，它就盖过默认值（空的 `ORG_CONCURRENCY=` 不算）：写成 1，同一个用户还是一次一单。开槽位之前把这一行删掉，启动行要显示 `jobs per org: N`（N = 槽位数）。
- 一个 state 文件夹只跑一个 worker 进程（同一个案子不同时跑两个 job，这一点只在一个进程里保证）：每个 worker（不管开不开槽位）启动时锁住 `<state>/worker_slots.lock`，再按它用的每个 Chrome 端口锁住 `autopilot-worker-chrome-<port>.lock`（在 `WORKER_LOCK_DIR`，默认临时文件夹；同一台机器上的所有 worker 要看到同一个文件夹，不要开 systemd 的 `PrivateTmp`；用容器（Docker、Fly）时，除非这个文件夹是共享挂载，否则不支持开槽位），第二个（同一个 state 文件夹或同一个 Chrome）就拒绝启动，报错里写出被占住的那个锁文件（不然它启动时会关掉第一个的步骤标签页）；进程结束（包括被 kill）锁自动放开；锁文件本身打不开（例如临时文件夹里有别的用户建的同名文件）时，启动报 `cannot open the worker lock file …`，不是「另一个 worker 在跑」，把 `WORKER_LOCK_DIR` 设到这个用户自己的文件夹。不开槽位、打开写入且 `ORG_CONCURRENCY` 大于 1：启动时就拒绝（每个 job 的 `concurrency_unsafe` 还留着当第二道保险）。
- 步骤开的标签页 id 记在 `<state>/step_tabs.json`；job 结束时关掉自己的；重启时按 id 关掉上次留下的（`WORKER_SLOTS=1` 也关，回滚之后不会因为旧标签页变成 `several_tabs`；Chrome 里已经没有的 id 直接删掉），从不关主标签页、从不关窗口的最后一个标签页。

「稍后再试」（Merimen 读不到、没有已登录标签页、表单打不开等）：job 放回队列时写 `jobs.not_before = now() + backoff_seconds(attempts)`，到时间才会再被领取。等待越来越长：30 秒、2 分钟、10 分钟、30 分钟、1 小时、2 小时、4 小时、4 小时；**第 9 次还是不行才改为 `failed`**（前后大约 12 小时，owner 2026-12-22：我们这边的问题自己一直试，不叫人按按钮）：时间线多一行「Stopped after 9 tries over about 12 hours. It will not be tried again by itself.」，案子的 `error` 写上原因，案子状态不变。`photo_model` 只试 3 次（用户在命名台等它）。放回再试、脚本失败、worker 自己出错、租约过期共用同一个 `attempts` 计数、同一个上限和同样的等待（`jobs.py` 的 `BACKOFF` / `MAX_TRIES`）。不算次数的：被登出、同车牌的案子还在跑、等 Chrome、等登录、worker 重启。不需要迁移（`not_before` 来自 0007）。

一个 worker 可以开多份 Chrome 配置（`WORKER_ACCOUNTS=default:9222,b:9223`），一份配置一个 Merimen 登录。多台机器共用同一个 Neon，各领各的 job，但只在每台都是 `WORKER_SLOTS=1` 时；开槽位时只跑一台机器（同一个案子不同时跑两个、一次只建一个案子，这两条只在一个进程里保证，没有自动检查）。

## Chrome

- 每个 tick 先问调试口（`/json/list`）。有回应就不再启动 Chrome；没回应才启动一次，30 秒内不重复启动（同一个配置目录再启动一次只会在原来的 Chrome 里多开一个标签页）。
- Chrome 启动时**不继承 worker 的密钥**。只传这些环境变量（有才传）：`PATH`、`HOME`、`USER`、`LOGNAME`、`SHELL`、`TMPDIR`、`DISPLAY`、`XAUTHORITY`、`WAYLAND_DISPLAY`、`DBUS_SESSION_BUS_ADDRESS`、`DESKTOP_SESSION`、`GNOME_DESKTOP_SESSION_ID`、`KDE_FULL_SESSION`、`KDE_SESSION_VERSION`、`LANG`、`LANGUAGE`、`TZ`、`FONTCONFIG_FILE`、`FONTCONFIG_PATH`、代理变量（`http_proxy`、`https_proxy`、`no_proxy`、`all_proxy`、`auto_proxy`，大小写都算；`SOCKS_SERVER`、`SOCKS_VERSION`）、`CHROMIUM_FLAGS`、以及 `XDG_*` 和 `LC_*`。`XDG_RUNTIME_DIR` 和 `DBUS_SESSION_BUS_ADDRESS` 要留着：Wayland 的 socket 在前者里，Chrome 通过后者找桌面的密钥库（cookie 用它加密），少了会读不出已登录配置里的 cookie。
- 这台机器的 Chrome 还需要别的变量（例如 `LD_LIBRARY_PATH`）：把**名字**写进 `CHROME_ENV_PASS`（逗号分隔）。名字里带 KEY / TOKEN / SECRET / PASSWORD / CREDENTIAL / COOKIE / DATABASE_URL 的一律不传，写了也不传。

## 这台机器上的文件

- 下载的照片放在 `<WORKER_STATE>/files/<案子 id>/<job id>/<照片 id>-<文件名>`（目录 0700、文件 0600），**job 一结束（成功或失败）只删它自己的 `<job id>` 目录**（案子目录空了也一并删），同一案子的另一个 job 的文件不受影响。只有 `photo_model` 这一步下载；intake 不再把案件 PDF 下载到这台机器（没有东西读它们，Jev 页面检查是直接在内存里读 Blob）。数据库里的文件名当作不可信：目录部分（`/`、`\`）和控制字符去掉，过长截短，所以写不到目录外面。
- 启动时和之后每小时清一次：`<WORKER_STATE>/files` 下 6 小时没动过的东西全部删除（被强杀的 job 留下的、以及旧版本平铺在这个目录里的文件）。符号链接只删链接本身。
- 环境文件里是全部密钥，只能给启动 worker 的那个账号读：`sudo chown root:root /etc/autopilot-worker.env && sudo chmod 600 /etc/autopilot-worker.env`（systemd 用 root 读 `EnvironmentFile`；用 pm2 或 docker compose 时把属主换成启动它的那个账号）。

## 照片

`PHOTO_WORKER=on` 时网站不再把照片发给 Claude，由 worker 写入 `model_name`、`confidence`、`alts`、`name_state`、`named_by = dinov2`、`model_rev`（店主 2026-12-01）。案子有照片就排一个 `photo_model`（读完文件后、加照片后、worker 跟进时）。模型失败、或排队 15 分钟 worker 也 15 分钟没心跳：页面显示 “Photo model not available” 和 Retry，时间线记一行，并给机构主人发一封邮件；**绝不自动改由 Claude 起名**。机构设置 `organizations.photo_fallback = ask` 时页面多一个 “Name with Claude instead” 按钮（默认 `off`，没有这个按钮）。`PHOTO_WORKER_FALLBACK` 已经没用了。权重在私有仓库 `chunhee00/mrm-photo-model` 的 `production/`，用 `predict_case.py auto` 加载。这台机器没有 GPU，`PRED_BS` 默认 4。

照片模型怎么跑起来（2026-11-28 修好；之前 worker 没装 torch、也没有权重，每次都 `predict failed` 退回 Claude）：

- 依赖：CPU 版 torch（`pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0`）、`numpy`、`huggingface_hub`（`requirements.txt`）。DINOv2 的模型代码放在 `DINOV2_HUB`（Docker 镜像里是 `/opt/dinov2_hub`，固定 commit 7764ea0；不用 Docker 时自己下载到那里，或放在 `~/.cache/torch/hub/facebookresearch_dinov2_main`）。
- 权重：第一次起名时用 `HF_TOKEN` 从 `HF_MODEL_REPO`（默认 `chunhee00/mrm-photo-model`）下载 `production/` 到 `PHOTO_MODEL_DIR`（默认 `<WORKER_STATE>/photo-model`），之后不再下载。设了 `HF_MODEL_REVISION`（模型仓库的 commit）时，文件夹不是这个版本就重新下载一次：换模型 = 改这个设置再重启，不用手动删文件夹。`production.json` 里的 `models/…` 路径会改写成这个文件夹里的文件（`production.resolved.json`），缺任何一个文件就是 `model missing`。下载和改写有文件锁，几个案件同时起名也只下载一次。
- 名字：模型的名字先过店里的命名规则再写入。规则只有一份：`typesafe/photo_train/name_rules.py`（店主 Mac 上的 `naming.py build` 也用它；新规则只加在那里，具体规则见那个文件和 playbook 10/11）。规则加载不了就算这一步失败（页面显示 Retry），不会存没处理过的名字。
- `predict_case.py` 和店主 Mac 上的生产版一样（含 2026-11-19 照片不跳边规则，没有 Jev）。同一时间只跑一个 `predict_case`（两个 ViT-L + ViT-B 进程会抢 CPU、内存翻倍）。超时按照片数算：`max(600, 300 + 8×张数)` 秒；超时也算失败，页面显示 Retry。

## 运行

单机：

```sh
sudo cp .env.example /etc/autopilot-worker.env
sudo chown root:root /etc/autopilot-worker.env && sudo chmod 600 /etc/autopilot-worker.env  # 里面是密钥，别人不能读
# 填上值。不要把这个文件提交。
sudo cp autopilot-worker.service /etc/systemd/system/
sudo systemctl enable --now autopilot-worker
```

也可用 pm2：`pm2 start /opt/mrm/worker/run.sh --name autopilot-worker --interpreter bash`。

多台：`worker/docker-compose.yml`，或 `worker/fly.toml`（示例，机器规格要在 Fly 上另选）。镜像的构建目录是仓库根目录，Docker（BuildKit）读的是 `worker/Dockerfile.dockerignore`：只送 `worker/` 和 `typesafe/photo_train/` 进去，本地的 `.env`、状态目录、`__pycache__`、测试都不进镜像。`worker/.dockerignore` 是同一份规则，给以 `worker/` 为构建目录的情况用。健康检查是 `GET /health`（`WORKER_HEALTH_PORT`，默认 8080），不访问 Merimen。

Phase A / B 在写入 Merimen 之前先做演练。`MERIMEN_WRITES` 和 `WORKER_SUBMIT` 都不是 `on` 时，不会提交。CI 不登录 Merimen。

`WORKER_LOGIN_ONLY=on`（2026-12-02，换机测登录用）：只做心跳、Merimen 登录检查/自动重登、回收过期租约、清理，**从不领任何 job、也不给真实案子排新的步骤**。关掉 `MERIMEN_WRITES`/`WORKER_SUBMIT` 也挡不住领到真案子（领 job 和写入是两个独立开关），所以在一台新机器上第一次确认自动登录能不能走通，要用这个开关，不要只靠关写入。正常情况下登录/重登只在有 Merimen job（phase_a / phase_b）等着时才会试（`_relogin_wanted`，不然白登录一次也没用）；这个开关开着时跳过这条「有 job 才登录」的检查（其它保护都还在），不然一台刚换过来、还没有真实案子的新机器会一直卡在 `relogin_no_job`，永远测不到登录。

## 建案子（Phase A 第 1 步，计划 issue #113）

Worker 用本机 Chrome 里已登录的 Merimen 标签页（Playwright 连本机调试口，和截图同一种方式）打开建案表单 `dsp_clmreg`，按 `cases.case_data`、用户保存的 manager / adjuster、以及这个案子的工坊（见下）填表。选择器和顺序来自主人的脚本 `tools/mrm-bot/createpar2_sinar.mjs` 和 `playbook/02-create-case.md`。session 标记（CFID、CFTOKEN、USID、RID）只从已登录标签页的地址里取，不写日志、不存库。

两个开关，默认都关：

1. `MERIMEN_DRYRUN=on`：演练。新开一个标签页，填完整张表，逐项读回检查，关掉标签页。**不保存。** 案子时间线写一行：检查了什么，或缺什么。演练时工坊只“看”（`peek_workshop_for_case`），不锁定，用户还能改。
2. `MERIMEN_WRITES=on` 且 `WORKER_SUBMIT=on`：真保存。先用只读的 `peek_workshop_for_case` 看工坊并填表、检查，**只有全部通过才在点 Next 之前一刻**调用 `claim_workshop_for_case` 锁定工坊（要和表单上的一致；返回 `None` 就停，绝不退回工坊 1），再点 Next。保存后设 manager 和 adjuster，把 caseid（和 extid）写回案子。

演练先跑，确认没问题再开第二组。**`MERIMEN_DRYRUN=on` 优先于另外两个开关**：只要它开着，不管 `MERIMEN_WRITES` 和 `WORKER_SUBMIT` 是什么，都只填表检查、什么都不保存。真保存必须把它关掉（或不设）。

停下来的情况（案子进入 `waiting_user`，时间线写明原因，不自动重试）：缺资料（写明缺哪项）、用户信息不全、工坊缺失或查到的不是恰好一行、保险公司不在表里（Lonpac 和 Tune 已在表里，2026-12-09）、Liberty 看不出地区、车型没把握（前两名太接近）、某个下拉选项找不到、Merimen 出现“已有进行中的案子”提示（**不会自动确认**，因为崩溃后重试也会碰到同一个提示，会建出第二个案子）、Merimen 拒绝表单（显示它自己的话）、保存后落地页不明（重试前先看 worklist）。没有已登录标签页或表单打不开：稍后重试（见「队列」）。

只自动化了建案这一步。建好之后案子进入 `waiting_user`，时间线写明 Adjuster Report、文件和照片还没有自动化，截图里程碑只记“案件已打开”。已有 Merimen 编号的案子不会再建第二个。manager 或 adjuster 在 Merimen 里匹配不上：案子照样记下编号，时间线请人手动补。

**已知限制（建案子）**：
- 选择器没在真实网站上验证过，APC bot 的演练就是验证；演练通过标准写在 `/mnt/project-files/merimen-login/APC-BOT-ADDENDUM-3-create-case.md`，没过标准不开写入开关。
- 一次只建一个（只限旧的进程内建案路径）：建案子这一步用锁排队（`WORKER_SLOTS` 大于 1 也一样，计划 #150）。生产用 Mac 脚本（`WORKER_MAC_SCRIPTS=on`）时不排队，多个案子同时建（主人 2026-12-05；review r16）。「按过 Next」标记用事务里的 advisory lock 加条件写入，第二个 worker 拿不到标记就到不了 Next。
- Next 之前不会去 worklist 搜重复；Merimen 只在 1 天内有进行中的案子时才弹重复警告。出现 `create_unclear` / `duplicate_warning` / `unexpected_dialog` 都要先在 worklist 搜车牌。
- 「预计费用」固定选 `10,000 - 12,500`（和主人的脚本一样）；创建时还不知道撞击方向，损失描述先用中性文字。
- 点 OK 只点保险公司 API 提示和积分框（有白名单）；任何别的框、任何在问问题的框都不点，案子停下。
- 锁定了工坊但没按成 Next（本机失败）：标记已写，案子停下等人；人确认 Merimen 没有这个案子后，插一行 `create_cleared`（工坊锁不能自动放开，要在后台处理）。
- Jev 的保险公司/Liberty 地区检查还在 Phase A 之后跑，只警告不拦；建案前不跑。

## 迁移

`web/drizzle/0007_worker.sql` 只新增表和 `jobs.not_before`。`web/drizzle/0008_case_screenshots.sql` 只新增表 `case_screenshots`（可重复执行），并在角色 `autopilot_worker` 存在时给它 `SELECT, INSERT, UPDATE`（没有 DELETE）。生产库要等主人点头之后再跑 `npm run db:migrate`。本文件不会替你执行。
`web/drizzle/0017_worker_case_extras_grant.sql` 只给角色 `autopilot_worker` 加 `case_extras` 的 `SELECT`（worker 读照片台用 Space 加的零件，从不写）。2026-11-27 对照生产库查过 worker 用到的每张表，只缺这一张。

如果 PR #31 也要用 0007 这个编号，后合并的那个改号即可（迁移按文件名排序执行，每个文件都可重复执行）。

## Step 2 和学习数据（Phase B）

用户按「完成」之后，Phase B 在照片对齐之后做 Step 2：按**最终照片名字**（加上用 Space 加的、没有照片的部件）从 Merimen 的 catalogue 规划 parts + labour（`step2.py`，移植自 `typesafe/step2_plan.py`），再做照片名字和 Select Parts 的双向核对（`step2_check.py`，移植自 `tools/naming-desk/sync_check.py`）。结果写进 `step2_log`。

真正勾选时（两个写入开关都开、`MERIMEN_DRYRUN` 关），catalogue 里没有的部件会在 dsp_details 上加成手动行（`manual_price.py`）：分组跟同侧的保险杠（Suspension Crossmember 放 130，Rear Panel Inner Trim 放 70），Bumper Clips 固定 15 × 10.00，其它用主人的参考价（`tools/price_lookup.py ref`，同车型 → 同品牌 → 同档次 → 同级别）。只有别的档次的价格、或者没有价格的部件不加，双向核对会把它列出来给人处理。价格数据默认读仓库的 `tools/` 文件夹（Docker 镜像里是 `/app/tools/`），`PRICE_DATA_DIR` 可以改成别的文件夹。
- 没有真实的 Merimen 适配器：默认适配器读不到 catalogue、也不能点选。`MERIMEN_WRITES` 和 `WORKER_SUBMIT` 没有同时是 `on` 时只记录计划（dry run）。
- `STEP2_AI=on` 且设了 `ANTHROPIC_API_KEY`（可选 `STEP2_MODEL`）时，AI 用 playbook 的 step2 文件复核计划：只能加 catalogue 里有的项、加手工行、去掉伴随件，不能去掉有照片的项。出错就用规则计划。
- 用户的最终名字写进 `photo_learning`（改过的标 `changed`）。取走：`python -m autopilot_worker.learning export`（JSON lines，取走的行会标记）。

## 跑 Mac 的批次脚本（`WORKER_MAC_SCRIPTS=on`，计划 egm-mac，owner 2026-11-29）
开着时 phase_a / phase_b 不用 worker 自己的 Merimen 步骤，而是跑 repo 里的 `tools/batch/phase_a.py`、`phase_b.py`、`tools/step2/apply_plan.py`（结尾跑 `finish.py`），和 Mac 上一模一样。关掉（不设）就回到 worker 自己的步骤；注意已经用批次脚本开始的案子不能这样回滚（旧步骤不读批次脚本留下的记号）。
- 先在这台机器跑一次 `HOME=~/apc-worker/home bash worker/mac_host/setup.sh`：把 `tools/mrm-bot` 装到 `~/mrm-bot`、放好车型清单，并检查 node、playwright-core、PyMuPDF、`claude`（Step 2 规划用）和 Chrome。全部 OK 才开。
- 每个案子一个批次文件夹：`<WORKER_BATCH_ROOT>/<case id>/`（默认 `~/mrm-bot/worker_batches`，一台机器一个：同一台机器上的几个 worker 进程要用同一个，脚本靠它看到同车牌的其它案子）。Phase B 要在做 Phase A 的那台机器上跑（照片计划和目录在那台机器的 `~/mrm-bot`）。两个 phase 之间保留，`ids.txt` 保证一个案子不会建两次。
- Step 2 规划：`WORKER_PLANNER_CMD`（默认 `claude`）按 `tools/step2/slim_brief.py` 的短提示（`WORKER_SLIM=off` 时按 `tools/step2/brief.md`）写 `~/mrm-bot/s2/final_plan_<车牌>.json`，`WORKER_PLANNER_TIMEOUT` 秒（默认 900）。
- 没开写入（或 `MERIMEN_DRYRUN=on`）时脚本以 `TEST=1` 跑：不建案子、报告只演练、不上传、不应用 Step 2 计划。
- 脚本打印的这个案子的行会写进案子时间线（每次最多 36 行）。只有缺文件、名字不在 Merimen 名单里才等用户；可能是同一部车的第二个案子由我们这边的人看，不问用户；其它没成功的步骤 worker 自己再做一次，还不行就留一条提醒（`NOTE …`）继续；我们这边的失败按「稍后再试」自己再试，最多 9 次、前后约 12 小时，还不行才停在「我们这边」，不用用户做什么。完整的表在 `egm-mac/design.md` 的 “What stops a case”。不会提交给保险公司。
- 同一组名字已经勾过零件后，再按「完成」只跑最后的自动修正和检查，不会把整份计划再勾一次（人手改过的地方不会被覆盖）；名字改过就重新规划，只拿掉 worker 自己上次放进去的东西；人手加的、人手改过数量或评语的那一行不动（`tools/step2/replan.py`）。Step 2 没有完全落进 Merimen（勾选、手动行或 PDC 少了）是一条提醒，不会停。例外：Select Parts 页面没打开、Save 什么都没留下、估价单填不了、或者估价单上一行零件都没有。这种估价单不能当作做完，任务放回去再试，9 次都不行才停在「我们这边」。
- 每次手动 `git pull` 之后都要重跑 `HOME=~/apc-worker/home bash worker/mac_host/setup.sh`：脚本跑的是 `~/mrm-bot` 里的副本，不是 repo 里的文件。

### 门铃（`WORKER_DOORBELL=on`，计划 #273）
- 网站每次写数据库之后，往 R2 的 `doorbell/ring` 放一个新对象；worker 每个轮询（`POLL_SECONDS`）只对它做一次 HEAD。门铃变了、有 job 在跑、最近 180 秒内有动静（登录成功也算）、还有排队的 job（最多连续 30 分钟，见下一条）、「稍后再试」的 job 或登录核对到时间了（它自己醒来，再走 180 秒完整的，够重新登录加领案子）、或每 `WORKER_IDLE_FULL_SECONDS`（默认 1800 秒；Mac mini 上是 86400，一天一次）一次保底巡检，才走完整的一轮（问 Neon）；其余是安静轮：不碰 Neon，只写 R2 心跳（`heartbeat/<WORKER_ID>.json`，每 20 秒）。Neon 因此可以自动休眠。
- 一直没人能接的 job（那家公司登不进 Merimen，或它的 Chrome 没反应）：最后一次有动静之后连续试 30 分钟，之后隔 30 分钟、再隔 1 小时、再来每 2 小时看一次，还在等就再走 3 分钟完整的；中间 Neon 照样休眠。保底巡检也会找这种 job。网站放门铃失败时，它的下一次数据库查询会补放。
- 需要 R2 已配置（`R2_*`）。不设 `WORKER_DOORBELL`，行为和以前完全一样（只有 keepalive 线程例外：review r26 起一直在跑）。R2 出错一律当作门铃响了（走完整一轮）。
- Merimen 的「Continue Session」点击一直由独立线程负责（两种槽数、开不开门铃都一样；review r26）。
- 回滚：去掉 `WORKER_DOORBELL`，重启 worker。
