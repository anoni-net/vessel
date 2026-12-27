# deploy

入口網站的部署：nginx 提供建置好的前端，`/api/` 轉給後端。後端、worker 與 PostgreSQL 用 `docker-compose.yml` 啟動。

## 密鑰放在 /etc/vessel

密鑰不放在 repo 的目錄裡。主機通常會備份應用程式的目錄與資料庫的 dump，帳號號碼的 pepper 如果跟資料庫的備份放在一起，資料庫外洩時就保護不了帳號號碼。

| 檔案 | 內容 | 遺失的後果 |
|---|---|---|
| `/etc/vessel/api.env` | `VESSEL_DATABASE_URL`、`VESSEL_ACCOUNT_PEPPER`、`VESSEL_HMAC_KEY` | pepper 或 HMAC 金鑰遺失，所有帳號都無法登入，邀請碼也全部失效 |
| `/etc/vessel/db.env` | `POSTGRES_PASSWORD`，只在第一次建立資料庫時使用 | 可以進資料庫容器重設 |
| `/etc/vessel/owner.env` | `VESSEL_OWNER_DATABASE_URL`，擁有資料表的帳號，只給遷移使用 | 可以進資料庫容器重設 |
| `/etc/vessel/ssh/key`、`known_hosts` | 呼叫節點 `awgctl-remote` 的金鑰與節點的主機金鑰 | 重新產生，再換掉節點上 `authorized_keys` 的那一行 |

連線檢測的 UDP 測試預設使用 Cloudflare 的公開 STUN 伺服器（`stun.cloudflare.com:3478`），`api.env` 加上 `VESSEL_STUN=<主機>:<埠>` 可以換成其他伺服器，設成空值就不顯示這一項。

`VESSEL_ACCOUNT_PEPPER` 與 `VESSEL_HMAC_KEY` 要另外備份在主機以外的地方，例如維護者的密碼管理器，而且不要跟資料庫的備份放在一起。這幾個檔案的權限都是 600，擁有者是 root。

資料庫有兩個帳號：

- `vessel`：擁有資料表，也是資料庫的管理者，只用在部署時的遷移（compose 的 `migrate`）與主機的備份
- `vessel_app`：後端、worker 與 `app.admin` 使用，只能讀寫資料，不能改資料表的結構，也不能在資料庫的容器裡執行程式。帳號與密碼由遷移依 `api.env` 的 `VESSEL_DATABASE_URL` 建立，要換密碼時改那一行再部署一次。之後新增的資料表，遷移會一併開放給它，遷移的檔案裡不必另外授權

沒有 `owner.env` 時，遷移與後端都用 `VESSEL_DATABASE_URL` 的帳號，跟分成兩個帳號之前相同。要部署分開之前的版本，先把 `api.env` 的 `VESSEL_DATABASE_URL` 換回 `vessel`，舊版的遷移用 `vessel_app` 無法執行。

資料庫只接在沒有對外出口的網路（compose 的 `data`），只有遷移、後端與 worker 連得到它，它連不到網際網路。`deploy/test/database-test.sh` 用真的容器確認這些限制，以及從一個帳號換成兩個時資料不變。

## 第一次安裝

```bash
sudo install -d -m 700 /etc/vessel /etc/vessel/ssh
pw=$(openssl rand -hex 24)
printf 'POSTGRES_PASSWORD=%s\n' "$pw" | sudo tee /etc/vessel/db.env >/dev/null
printf 'VESSEL_OWNER_DATABASE_URL=postgresql://vessel:%s@db/vessel\n' "$pw" | sudo tee /etc/vessel/owner.env >/dev/null
printf 'VESSEL_DATABASE_URL=postgresql://vessel_app:%s@db/vessel\nVESSEL_ACCOUNT_PEPPER=%s\nVESSEL_HMAC_KEY=%s\n' \
  "$(openssl rand -hex 24)" "$(openssl rand -base64 32)" "$(openssl rand -base64 32)" | sudo tee /etc/vessel/api.env >/dev/null
sudo ssh-keygen -q -t ed25519 -N '' -C vessel-portal -f /etc/vessel/ssh/key
# 節點的主機金鑰：從節點本身讀出，跟既有的 known_hosts 核對過再寫入
sudo chmod 600 /etc/vessel/*.env /etc/vessel/ssh/*

cp deploy/.env.example deploy/.env           # VESSEL_API_PORT
sudo install -d -o "$USER" /srv/vessel/web /srv/vessel/web-onion
deploy/deploy.sh
```

資料庫容器以映像裡的 postgres 使用者（UID 70）執行，拿掉所有特權。後端與 worker 在容器裡以 UID 10001 執行（`api/Dockerfile`），不是 root，容器的檔案系統是唯讀的，只有 `/tmp` 可以寫入，而且只存在記憶體裡。`/etc/vessel/ssh` 與裡面的 `key`、`known_hosts` 因此屬於 UID 10001、權限 600，由 `deploy.sh` 每次部署時設定。手動改了 `known_hosts` 之後（例如換主機、加對照主機），執行一次 `sudo chown 10001:10001 /etc/vessel/ssh/known_hosts`，或重新部署，否則後端讀不到新的檔案，連不上節點。

接著在節點的 root `authorized_keys` 加上 `/etc/vessel/ssh/key.pub`，綁定 `awgctl-remote` 並限定來源（見 `node/README.md`），再設定 region 與開關：

```bash
cd deploy
docker compose exec api python -m app.admin regions set sg --node-host <節點的 tailnet IP> --open
docker compose exec api python -m app.admin settings redeem_paused true    # 正式開放前先暫停兌換
docker compose exec api python -m app.admin settings account_cap 230
```

nginx 的設定照 `nginx/vessel.anoni.net.conf`，`proxy_pass` 的埠要跟 `deploy/.env` 的 `VESSEL_API_PORT` 一致。來源要限定只接受 Cloudflare 的 IP，後端用 `CF-Connecting-IP` 做頻率限制，繞過 Cloudflare 直接連的話，這個標頭可以被偽造。範本把沒有經過 Cloudflare 的連線（tailnet 與區域網路）統一成 `direct`，共用一份額度，允許清單（`cloudflare-allow.conf`）新增 Cloudflare 以外的網段時，範本的 `geo` 要一起加。

登入、兌換與確認帳號號碼有兩層頻率限制。後端依來源限制每分鐘 10 次（`app/auth.py`）。nginx 在前面再限制一次，同一個來源每分鐘 20 次，全部來源合計每秒 5 次，超過時回應跟後端相同的 429，其他路徑不受影響。Cloudflare 上沒有設定頻率限制的規則。

nginx 的錯誤紀錄只留 `crit` 以上。後端回應太慢或請求被頻率限制擋下時，預設的等級會寫下請求的路徑與連線的位址，跟不記存取紀錄的做法不一致。改了範本之後執行 `deploy/test/nginx-test.sh`，它用真的 nginx 載入範本，確認後端收到的來源與頻率限制。

前端在 Node 22 的容器裡建置，主機不必安裝 Node.js。

onion 版（`vessel.<onion>`，#147）是同一份前端的另一個建置（`npm run build:onion`），放在 `/srv/vessel/web-onion`，nginx 的設定照 `nginx/vessel-onion.conf`。onion 版不送統計，圖片由 onion 這側的 `/vessel-assets/` 供應，意見回覆送到表單伺服器的 onion 位址，passkey 與連線檢測改成說明。

Tor 用 unix socket 把連線交給 nginx，不經過 Cloudflare，也沒有訪客的 IP。nginx 把 `CF-Connecting-IP` 統一設成 `onion`，所有 onion 的訪客共用一份登入與兌換的額度，經 Tor 的寫入另外由 nginx 限制總量。onion 版的登入 cookie 改用不帶 `Secure` 的 `vessel`（後端看 `Host` 判斷），部分開啟 onion 位址的瀏覽器不把 http 的 .onion 當成安全連線，會拒收 `Secure` 與 `__Host-` 的 cookie，nginx 要照範本把 `Host` 傳給後端。clearnet 的設定送出 `Onion-Location` 標頭，Tor Browser 會提示可以改用 onion 版。

## 更新

```bash
deploy/deploy.sh
```

會拉最新的 main、建置前端、更新 `/srv/vessel/web` 與 `/srv/vessel/web-onion`、重建映像、先執行遷移，再重啟後端與 worker。`/etc/vessel` 的檔案只有 root 能讀，所以 compose 用 sudo 執行。重啟後端與 worker 不影響已經連上的裝置，連線只經過節點。

資料庫的映像是官方的 PostgreSQL 再加一層 `apk upgrade`（`postgres/Dockerfile`），補上官方映像建置之後 Alpine 才發布的安全修正。`deploy.sh` 建置時沿用快取，資料庫的映像不變，部署不會重啟資料庫。要取得新的修正時（例如每週的漏洞比對列出資料庫映像的套件），另外重建並重啟資料庫：

```bash
cd deploy
sudo docker compose build --no-cache db
sudo docker compose up -d --wait db
```

重啟期間後端與 worker 有幾秒連不上資料庫，入口網站的請求會失敗，連線池之後換上新的連線。已經連上的裝置不受影響。換成 PostgreSQL 的下一個主版本要搬資料，不能這樣直接重建（`.github/dependabot.yml` 的註解）。

後端與 worker 的映像（`api/Dockerfile`）同樣在 Python 的官方映像上升級 Debian 的套件。`deploy.sh` 沿用快取，這一層只在 Dockerfile 或基底映像變動時才會重新執行。每週的漏洞比對列出後端映像的系統套件時，不用快取重建一次再重啟：

```bash
cd deploy
sudo docker compose build --no-cache api worker
sudo docker compose up -d api worker
```

重啟後端與 worker 不影響已經連上的裝置。

## 發行

Vessel 是部署給使用者的服務，沒有讓人下載安裝的版本。每次把變動部署到後端或節點之後，在維護者的電腦上建立一個發行，記錄這次部署了什麼：

```bash
deploy/release.sh --dry-run                    # 先看標籤與說明
deploy/release.sh                              # 建立 origin/main 的發行
deploy/release.sh --fixes 修正.txt <commit>    # 這次修正了已公開的漏洞
```

標籤是部署當天的日期（`2026.11.19`，同一天第二次是 `2026.11.19.2`），GitHub 的發行說明列出上一次發行之後合併的 PR。說明的第一段是這次修正的已公開漏洞，`--fixes` 的檔案一行一筆，寫上 CVE 或 GHSA 編號與影響的部分，沒有時寫「無」。

## 告警

worker 停擺時容器與 API 照樣是健康的，2026-10-27 就有一個多小時沒有讀到任何用量。worker 每完成一輪、每讀完一個節點的用量，都會在 `heartbeats` 表留下時間，後端在 `/internal/health` 回報這些時間與卡住的工作。這個路徑不在 `/api/` 底下，nginx 不轉送，只能從主機連後端的埠。主機上還有其他服務，`/etc/vessel/api.env` 設定 `VESSEL_HEALTH_TOKEN` 之後，端點只回應帶著這把密鑰的請求，其他請求得到 404。

`deploy/health_warn.py` 讀這個端點，下列情況推播到 ntfy，只在狀態改變時推一次，恢復時再推一次：

- worker 超過 5 分鐘沒有完成一輪
- 某個節點超過 20 分鐘沒有讀到用量
- 某個節點的網站自測超過 3 小時沒有更新（節點上的 `vessel-reach.timer` 停了，見 `node/README.md` 的「節點打不開的網站」）
- 某個節點探測的統計超過 3 小時沒有新的一筆（節點上的 `vessel-probe-watch.timer` 停了，或節點的 `awgctl-remote` 還沒有 `probe --csv`，見下方的「節點被探測的數字」）
- 有節點工作排隊超過 15 分鐘
- 有裝置在檢測時，分析主機比對用的名單超過 24 小時沒有更新（分析主機上的 `vessel-inspect-lists.timer` 停了或下載失敗，見 `inspect/README.md` 的「名單的更新」）
- 有裝置在檢測時，分析主機的磁碟用到 80% 以上（`DISK_FULL`）。研究檢測的資料在結束後保存 30 天，先暫停新的研究檢測（`settings research_open false`），再用 `analyze.py research list` 看各自的大小
- 後端沒有回應

節點打不開的網站另外比對，跟服務狀態頁一樣，只算某個節點打不開、其他節點打得開的網站。有網站新打不開或恢復時，推一則一般優先的通知，列出變化的網站。上一次的清單記在 `VESSEL_REACH_STATE`（預設 `~/.cache/vessel-reach.state`），第一次執行只記下清單，不推播。

取件號碼（`settings pickup_open`）有新的申請時，等待審核的數量比上一次多就推一則一般優先的通知。通知只有數量，申請的用途與說明在 m6 上用 `admin pickups` 查看後審核，等待超過 30 天的申請會自動刪除。上一次的數量記在 `VESSEL_PICKUP_STATE`（預設 `~/.cache/vessel-pickup.state`）。

用主機的 crontab 每 10 分鐘執行一次，`VESSEL_HEALTH_URL` 的埠跟 `deploy/.env` 的 `VESSEL_API_PORT` 一致：

```bash
*/10 * * * * VESSEL_NTFY=http://<ntfy 主機>/<topic> VESSEL_HEALTH_URL=http://127.0.0.1:<VESSEL_API_PORT>/internal/health python3 /home/ubuntu/app/vessel/deploy/health_warn.py >> /home/ubuntu/vessel-health.log 2>&1
```

後端設定了 `VESSEL_HEALTH_TOKEN` 時，把同一把密鑰放進只有執行 cron 的使用者能讀的檔案，crontab 那一行加上 `VESSEL_HEALTH_TOKEN_FILE=<檔案>`。密鑰在主機上產生，不經過其他地方：

```bash
umask 077; t=$(openssl rand -hex 32)
printf '%s\n' "$t" > ~/.config/vessel-health-token
printf 'VESSEL_HEALTH_TOKEN=%s\n' "$t" | sudo tee -a /etc/vessel/api.env >/dev/null; unset t
```

順序是先部署認得密鑰的後端，再放密鑰並重啟後端（`sudo docker compose up -d api`），當下就把 crontab 改好。沒有設定密鑰的後端跟原本一樣回應每個請求，`health_warn.py` 多帶的標頭不影響。

加上 `--force` 手動執行一次，可以確認通知收得到。

### 每日連線報告

`deploy/daily_report.py` 每天早上推一則短報告到 ntfy，取代手動整理的「今天的連線狀況」。報告的「昨天」是剛結束的 UTC 日（台北時間前一天 08:00 到當天 08:00），列出各城市連上的裝置與流量（跟前一天比較）、帳號數、各節點近 24 小時的探測數字、打不開的網站、新的服務狀態紀錄、等待審核的取件申請、容器與 worker 的狀態。資料來自 `admin daily` 的 JSON（只有總數）、`docker ps`、worker 近 24 小時的記錄檔（IP 與裝置 ID 先遮掉），以及 `health_warn.py` 的輸出與狀態。

下列情況另外推一則高優先的異常：

- 有新的服務狀態紀錄（`admin notices`），或有容器在上次報告之後重新啟動、沒有在執行
- worker 不正常：上次報告之後 `health_warn.py` 出現過不是 ok 的狀態、目前的狀態不是 ok，或 worker 的記錄檔有錯誤與警告
- 剛結束的 UTC 日裡，有城市同時連不上的裝置（failing）不為 0
- 近 24 小時有節點收到握手長度的封包（對照主機不算）
- 節點打不開的網站跟上次的報告不同（各城市所有不是 ok 的網站，比 `health_warn.py` 的範圍廣）
- 有取件號碼的申請等待審核（只有筆數）
- 讀不到後端的統計

門檻比 `health_warn.py` 的即時推播低，那邊是 failing 達 2 台、握手來源達 30 而且是平常的 3 倍、取件數量增加時才推，所以同一件事可能先收到即時推播，早上的報告又列一次。上一次的結果記在 `VESSEL_DAILY_STATE`（預設 `~/.cache/vessel-daily.json`），第一次執行只記錄，新的紀錄、容器重啟與網站變動這幾項從第二次開始比較。兩則都推播成功才更新狀態。

執行的使用者要在 docker 群組裡。m6 的時區是 Asia/Taipei，crontab 寫台北時間 08:10：

```bash
10 8 * * * VESSEL_NTFY=http://<ntfy 主機>/<topic> python3 /home/ubuntu/app/vessel/deploy/daily_report.py >> /home/ubuntu/vessel-daily.log 2>&1
```

加上 `--dry-run` 只印出兩則推播的內容，加上 `--test` 推播一次（標題標成測試），兩者都不更新狀態。

## 濫用的跡象

節點不記錄連線的目的地與時間，所以無法從紀錄查出是哪一台裝置做了什麼。節點先擋下常見的濫用（往外的 SMTP、內網與雲端 metadata 的位址、每台裝置同時 2,000 條連線，見 `node/start.sh`），其餘靠外部的訊號。

### 出口 IP 的黑名單

`health_warn.py` 每次執行都把各城市的出口 IP（`regions set --exit-ip`，換主機期間也包括舊主機的）逐一到 DNS 黑名單查詢，被列入時推一則高優先的通知，移出時推一則一般優先的通知。預設查 SpamCop、Barracuda、DroneBL 與 PSBL，2026-11 在 m6 確認這四份都能透過主機的解析器查詢。Spamhaus 拒絕經由公用解析器的查詢，要用的話先申請免費的 DQS 金鑰，在 crontab 加上 `VESSEL_DNSBL="<預設的四份> <金鑰>.zen.dq.spamhaus.net"`。查不到結果（逾時、名單拒絕查詢）時沿用上一次的結果，原因寫在 log。上一次的結果記在 `VESSEL_DNSBL_STATE`（預設 `~/.cache/vessel-dnsbl.state`）。只查 IPv4。

改了名單之後執行一次 `python3 deploy/health_warn.py --dnsbl`，每一筆都應該是 `clear` 或 `listed`，出現 `unknown` 代表那份名單無法從這台主機查詢。

### 用量與節點的計數

`/internal/health` 的 `usage_flags` 是本月三種帳號的數量：上傳超過下載而且上傳至少 1 GB、已經用了額度的三分之一而且照目前的速度月底前會用完、已經用完額度。瀏覽、影片與訊息多半是下載，上傳多的帳號可能在架站、做種或替別人轉送。`node_totals` 是各節點從容器啟動以來的 BitTorrent 封包數、這些連線傳了多少位元組，以及裝置連線數到上限的次數（`node/start.sh`），worker 讀用量時一起存下，`report` 的 `BitTorrent` 一行列出各節點的數字。加密的 BitTorrent 連線認不出來，所以封包數與位元組數都是下限。

`health_warn.py` 在任何一種帳號變多時推播，節點的計數從 0 變成大於 0 時推播一次，持續增加不再推播，節點重啟歸零後再出現才會再推。DNS 解析器異常結束的次數（`resolver-exits`）例外，每多一倍就用高優先再推一次，原因的查法見 `node/README.md` 的「解析器的自動恢復」。都只有總數，通知裡沒有帳號或裝置，上一次的結果記在 `VESSEL_USAGE_STATE`（預設 `~/.cache/vessel-usage.state`）。收到通知之後在 m6 上查 `account_usage`，只在需要處理時看是哪個帳號，看完不另外記下。

### 連不上的裝置

使用者所在的網路擋掉節點的回應時，節點仍然收得到裝置送來的連線請求，連線卻一直沒有建立。worker 每次讀用量時，把「上一次讀取之後收到這台裝置的封包，但最近一次建立連線的時間太舊，收到的不可能是資料」的裝置算成連不上，每個城市每天最多同時有幾台記在 `daily_stats.failing_devices`，`report` 的 `failing` 欄列出。某個城市同時達到 2 台（`health_warn.py` 的 `FAILING_ALERT`），或當天比上次更多時推播。網路直接擋掉裝置送出的封包時，節點什麼都收不到，這個數字看不出來。

判斷的依據用 `tools/handshake-check/run.sh` 在本機確認過，升級 AmneziaWG 之後再執行一次。

### 節點被探測的數字

各節點每小時統計打到 AWG 埠、不是裝置送來的封包（`node/README.md` 的「探測與掃描的觀察」），原本只存在節點的 `/var/lib/vessel-probe/hourly.csv`。worker 每 30 分鐘用 `awgctl-remote probe --csv` 讀一次各節點最近兩週的紀錄，存進 `probe_hours`，已經有的小時不覆寫，保存 400 天。節點換主機或被封鎖之後，之前的紀錄仍然留在後端。存的只有每小時的總數，來源的位址不會離開節點的記憶體。規劃見 toomore/anoni-net-ws#487。

`/internal/health` 的 `probe` 是各節點近 24 小時的總數與前 7 天平均每天的數量。`health_warn.py` 在某一項同時達到下限、而且是平常的 3 倍以上時推一則高優先的通知，回到平常時再推一則，上一次的結果記在 `VESSEL_PROBE_STATE`（預設 `~/.cache/vessel-probe.state`）。前 7 天的紀錄不到 72 小時的項目不比較。

| 項目 | 下限（近 24 小時） |
|---|---|
| `handshake_sources`，送出握手長度封包的來源 | 30 |
| `handshake_china`，其中登記在中國的來源 | 10 |
| `probe_packets`，不是裝置送來的封包 | 500,000 |
| `china`，登記在中國的來源 | 10 |
| `dropped`，超過額度被丟棄的封包 | 1 |

一天的來源數是各小時相加，同一個位址出現在三個小時算三次。一台已經刪除、用戶端還在重試的裝置，一天最多是 24 個握手長度的來源。用戶端每 5 秒嘗試一次，每次在握手之前另外送 4 到 9 個偽裝用的封包，一天大約是 9 萬到 17 萬個封包。下限訂在這之上。這些下限是依第一週的紀錄估的（`health_warn.py` 的 `PROBE_SIGNALS`），累積四週之後再調整。通知會列出其他節點同一項的數字：每個節點一起增加多半是一般的網路掃描，只有一個節點增加才需要進一步看。

節點另外記兩組對照用的數字（打到同一個埠號的 TCP、打到一個沒有服務的 UDP 埠，見 `node/README.md` 的「對照用的計數」），一起存進 `probe_hours`，不參與推播，判讀時拿來跟上面的項目比較。

每天與每小時的數字用 `python -m app.admin probes [--days N]` 查，`--csv` 印出每小時的紀錄，寫觀察報告時從這裡取資料。

部署時先更新各節點的 `/usr/local/sbin/awgctl-remote`，再部署後端。節點還沒更新時 worker 讀不到，每一輪重試，其他工作不受影響。

### 對照主機

對照主機是一台沒有 Vessel 的主機，跟某個城市的節點在同一家主機商、同一個地區，執行同一支 `vessel-probe-watch.sh`（`PROBE_ONLY=1`，見 `node/README.md` 的「沒有 Vessel 的對照主機」）。它數到的是任何主機在那裡都會收到的掃描，以及長度剛好等於握手的封包，判讀節點的數字時拿來當背景值。一個城市最多一台。它的紀錄一樣存進 `probe_hours`（`control` 欄），不會出現在城市清單與服務狀態頁，`admin probes` 把它列在節點後面（每天的表格是 `<城市>+`，`--csv` 是 `<城市>-control`），節點的數字觸發推播時，通知附上對照主機同一項的數字。對照主機超過 3 小時沒有新的一筆時，跟節點一樣算進異常。

對照主機不在 tailnet 上時，worker 經過一台在 tailnet 上的跳板連過去，兩段都用 `/etc/vessel/ssh/key`，兩台的主機金鑰都要在 `/etc/vessel/ssh/known_hosts`。跳板停機時讀不到對照主機，節點的讀取不受影響。

跳板的 `authorized_keys`，金鑰只能轉送到對照主機的 SSH，不能開 shell 或執行指令：

```
restrict,port-forwarding,permitopen="<對照主機的 IP>:22",command="/bin/false" ssh-ed25519 AAAA... vessel-portal
```

對照主機 root 的 `authorized_keys`，金鑰只能讀出紀錄：

```
command="/opt/vessel-node/host/vessel-probe-watch.sh csv",restrict,from="<跳板的對外 IP>" ssh-ed25519 AAAA... vessel-portal
```

主機金鑰從兩台主機本身讀出，核對過再寫入 `known_hosts`，接著設定：

```bash
cd deploy
sudo docker compose exec api python -m app.admin probe-controls set sg --host <對照主機的 IP> --jump <使用者>@<跳板的 tailnet IP>
sudo docker compose exec api python -m app.admin probe-controls          # 讀到之後列出筆數與最後一筆的時間
```

位址只存在資料庫，不寫進 repo。`probe-controls remove <城市>` 停止讀取，已經收進來的紀錄留著。

### 被列入或收到 abuse 通知時

主機商轉來的 abuse 通知會寄到主機帳號的 email，要確認維護者看得到。處理的順序：

1. 通知裡有目的地或埠的話，先在那個節點暫時擋下，回覆主機商已經處理
2. 用 `report` 看那個城市的流量與連線裝置數，對照最近有沒有用量或節點計數的通知
3. 同一個城市一再出現，評估收緊每台裝置的連線數，或暫停兌換（`settings redeem_paused true`）
4. 到黑名單的網站申請移除，多數名單在問題停止之後也會自動移除

## 換主機與更換標頭保護金鑰

`HeaderProtectionKey` 每個節點一把，那個節點所有裝置的設定檔都帶著同一把。設定檔外流、懷疑金鑰被拿去辨認 Vessel 的封包時才需要更換。更換之後，舊的設定檔全部連不上，AmneziaWG 也不會顯示錯誤，使用者要新增裝置、匯入新的設定檔。

有兩種做法。換主機時直連的裝置本來就要重新建立，一併更換金鑰不會增加使用者的步驟，舊的設定檔在舊主機關閉之前也照常可用，所以優先採用第一種。

| 做法 | 舊的設定檔 | 適合的情況 |
|---|---|---|
| 換主機時一併更換 | 在舊主機關閉之前照常連線 | 節點的 IP 也被封鎖，或時間允許準備新主機 |
| 在原本的主機上更換 | 當下全部斷線 | 節點的 IP 沒有被封鎖，而且不能等新主機 |

### 換主機時一併更換

1. 在新主機照 `node/README.md` 的「安裝」完成設定。`setup.sh` 會產生新的 `HeaderProtectionKey`，不要用舊主機的覆蓋
2. 有中繼通往這個城市時，在中繼上新增一條轉送到新主機的路線，用另一個埠。舊的路線維持轉送到舊主機
3. 暫停新增裝置：`regions set <ID> --node-host <舊主機的 tailnet IP> --closed`，舊的中繼路線也用 `relays set` 設成 `--closed`
4. 從舊主機複製三樣東西到新主機的 `/opt/vessel-node`：`server/interface.conf` 裡的 `PrivateKey` 那一行、`peers/` 與 `suspended/`。`server/` 的其他內容留用新主機的。接著在新主機執行 `awgctl apply`
5. 執行 `regions move <ID> --node-host <新主機的 tailnet IP> --exit-ip <新主機的公開 IP> --until <舊主機關閉的日期>`，直連的裝置會標成需要新的設定檔。這個指令會提醒把中繼改指新主機，一併更換金鑰時不要照做，舊的設定檔在新主機上無法使用
6. 重新開放：`regions set <ID> --node-host <新主機的 tailnet IP> --open`，並用 `relays set` 開放新的中繼路線
7. 直連與透過中繼各新增一台測試裝置，在 `/check/` 確認連得上
8. 用 `messages add --region <ID>` 公告。透過中繼的裝置不會被標記，公告要寫明這些裝置也要重新建立
9. 到關閉日期之前，入口網站的刪除、暫停與限速只會送到新主機。這段期間刪除的裝置，也要在舊主機執行 `awgctl remove <裝置 ID>`
10. 到了日期，關閉舊主機，移除中繼上舊的路線

### 在原本的主機上更換

不需要重啟容器，也不影響節點上的裝置清單，但所有裝置會立刻斷線，包括透過中繼的裝置。裝置頁不會提醒，只能靠公告，所以先用 `notices` 與 `messages add --region <ID>` 說明時間與要做的事，再到節點上執行：

```bash
cd /opt/vessel-node/server && umask 077
cp -p interface.conf interface.conf.bak && cp -p client-params.conf client-params.conf.bak
HPK=$(docker run --rm --network none --entrypoint awg vessel-node:latest genkey)
sed -i "s|^HeaderProtectionKey = .*|HeaderProtectionKey = $HPK|" interface.conf client-params.conf
awgctl apply
```

新增一台測試裝置，在 `/check/` 確認連得上之後，刪除兩個 `.bak`。要退回時把兩個 `.bak` 複製回去，再執行一次 `awgctl apply`，舊的設定檔就能恢復連線，更換期間建立的裝置則要重新建立。

### 更換之後的觀察

節點無法辨認舊設定檔送來的封包，不會算進任何一台裝置，所以 `report` 的 `failing` 不會增加。還有多少人沒有換，從 `report` 的 `active` 是否回到更換之前的數量判斷。

2026-12-28 用 `amneziawg-go:3.1.20261221` 在本機的容器裡測過下列情況，正式的節點還沒有執行過這些步驟：

- 在原本的主機上更換後，舊的設定檔立刻斷線，換回原本的金鑰後恢復
- 新主機用新的金鑰、沿用舊主機的伺服器私鑰時，新的設定檔可以連線，舊主機上的裝置不受影響
- 中繼改指金鑰不同的主機時，舊的設定檔連不上。金鑰相同時約 20 秒後恢復連線

## Cloudflare

- 主機名稱經 Cloudflare 代理
- 對這個主機名稱關掉自動注入的 Web Analytics 與 JS Detections，頁面的 CSP 也會擋下它們
- 不快取
- 連到主機時驗證主機的憑證（SSL 模式 Full (strict)），用 Configuration Rule 只對 Vessel 的主機名稱設定
- zone 開著「Add security headers」（Managed Transform），它把 nginx 送的 `Referrer-Policy: no-referrer` 換成 `same-origin`、`X-Frame-Options: DENY` 換成 `SAMEORIGIN`。這個開關不能只對一個主機名稱關掉，關掉會影響同一個 zone 的其他網站，所以維持開啟。頁面的 `<meta name="referrer">` 與 CSP 的 `frame-ancestors 'none'` 不受影響，仍以較嚴格的為準
- 頻率限制不在 Cloudflare 上，由 nginx 與後端負責，見「第一次安裝」
- `/dns/` 的即時檢測另外用到四個主機名稱 `vessel-dns-0` 到 `vessel-dns-3.anoni.net`，都是經代理、CNAME 到同一台主機的紀錄，nginx 的設定照 `nginx/vessel-dns.anoni.net.conf`。只回應 `/check`，只允許 `https://vessel.anoni.net` 讀取，不記存取紀錄。入口網站 CSP 的 `connect-src` 要列出這四個主機名稱

## 檢測確認頁的憑證

每個節點的檢測確認頁（`https://vessel-confirm.anoni.net/`，見 `node/README.md` 的「確認頁」）各有一張 Let's Encrypt 憑證，由 worker 自動更新（`app/certs.py`）。沒有設定 `VESSEL_ANALYSIS_HOST` 時不提供檢測，也不會申請。

- worker 每 6 小時讀取各節點憑證的起訖時間，剩下三分之一的效期時更新，效期縮短也適用。更新時從節點取得申請檔、向 Let's Encrypt 申請、再把憑證送回節點，私鑰一直留在節點
- 用網頁驗證（HTTP-01）：Let's Encrypt 讀取 `vessel-confirm.anoni.net/.well-known/acme-challenge/`，由後端回應（`app/acme.py`）。這個名稱要在 Cloudflare 設定成經代理、CNAME 到這台主機的紀錄，nginx 的設定照 `nginx/vessel-confirm.anoni.net.conf`。不需要 DNS 的權限
- 沒有連上 Vessel 的裝置打開確認連結時，會看到同一份 nginx 設定裡的說明，請他先連上
- 每次申請都使用臨時的 ACME 帳號，沒有要保存的金鑰，也不留聯絡方式

更新失敗時每 6 小時再試一次。憑證已經簽發、節點卻沒有換上時等 36 小時，Let's Encrypt 對同一個名稱每週只簽發少數幾張。剩不到 10 天，或讀不到某個節點的憑證時，`health_warn.py` 推播。原因用這兩個方式查：

```bash
sudo docker compose logs --since 24h worker | grep certs:
sudo docker compose exec db psql -U vessel -d vessel -c 'SELECT region_id, not_after, next_check, last_error FROM confirm_certs'
```

修正之後要立刻再試，把 `confirm_certs` 的 `next_check` 改成 `now()`。測試時在 `api.env` 加上 `VESSEL_ACME_DIRECTORY=https://acme-staging-v02.api.letsencrypt.org/directory` 可以改用 Let's Encrypt 的測試環境，它簽的憑證不受系統信任，節點不會換上。

## 裝置檢測

裝置頁的檢測（`app/inspections.py`）要有分析主機才會開放。`/etc/vessel/api.env` 加上 `VESSEL_ANALYSIS_HOST=<分析主機的 tailnet IP>`，沒有設定時開始檢測回 503。入口用跟節點相同的 SSH 金鑰連線，分析主機的 `authorized_keys` 要把這把金鑰限制在 `inspect/inspect-remote`，分析主機的 host key 也要加進 `VESSEL_SSH_KNOWN_HOSTS`。節點端的設定見 `node/README.md`，分析主機見 `inspect/README.md`。
