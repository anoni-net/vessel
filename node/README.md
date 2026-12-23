# node

Vessel 的節點。每台主機執行一個容器 `vessel-node`，裡面是 AmneziaWG 3.1 與兩個 unbound 解析器，裝在主機的 `/opt/vessel-node/`。

## 檔案

| 檔案 | 放在主機的 | 用途 |
|---|---|---|
| `Dockerfile`、`start.sh` | `build/`（只供 `drift-check.sh` 比對，節點不建置映像） | 最新穩定版的 Alpine（目前是 3.25）加上 unbound 與 iptables。AmneziaWG 的 `amneziawg-go` 從上游原始碼建置，`awg`、`awg-quick` 從官方 `amneziavpn/amneziawg-go` 映像的固定版本複製過來，見「升級」。`start.sh` 起 AWG、加 DNS 位址、設防火牆、起兩個 unbound |
| `setup.sh` | 根目錄 | 一次性安裝：確認映像已經載入（`image.sh`）、產生伺服器金鑰與共用參數、依 `node.env` 的 `RPZ_PRIMARY` 產生訂閱名單的 `rpz-zones.conf`、設 cron、啟動容器。名單在容器啟動之後由 unbound 向主伺服器取得。已經有 `server/interface.conf` 就中止 |
| `run.sh` | 根目錄 | 重建容器 |
| `awgctl` | 根目錄，連結到 `/usr/local/sbin/awgctl` | 管理使用者 |
| `pull-lists.sh` | 根目錄 | 向維護者的主機取得名單的變動。root 的 cron 在 UTC 04:37、10:37、16:37、22:37 執行，名單由主機在 7 分鐘前產生，見 `deploy/rpz/` |
| `exclude.txt` | 維護者的主機（`deploy/rpz/`） | 不該擋的網域與理由，見「排除清單」 |
| `unbound/*.conf`、`unbound/vessel.zone` | `unbound/` | 解析器的設定：`none.conf` 不過濾，`filter.conf` 同時服務兩種過濾。`vessel.zone` 讓廣告名單的 CNAME 目標在本機回 NXDOMAIN，見「擋下次數」。`forward-quad9.conf`、`forward-cloudflare.conf` 是有過濾的解析器轉發的對象，節點的 `forward.conf` 依 `node.env` 的 `DNS_FORWARD` 連到其中一份，由 `run.sh` 建立，見「轉發給 Quad9」 |
| `node.env.example` | 複製成 `node.env` | 每台節點各自的設定：公開 IP、AWG 的埠、名單主伺服器與分析主機的位址，以及選填的 `DNS_FORWARD`、`UPLINK_RATE`、`PROBE_CONTROL_PORT`。不進 repo |
| `host/vessel-inspect.conf` | `/etc/modules-load.d/` | 裝置檢測需要的核心模組，見「裝置檢測」 |
| `host/vessel-inspect-restore.service`、`host/vessel-inspect-restore.timer` | `/etc/systemd/system/` | 容器重新啟動之後，每分鐘把節點接受過的檢測加回去，見「裝置檢測」 |
| `host/99-vessel-node.conf` | `/etc/sysctl.d/` | 主機的核心參數，見「主機的調校」 |
| `host/docker-daemon.json` | `/etc/docker/daemon.json` | Docker 的設定：`live-restore`，見「主機的調校」 |
| `host/vessel-net-tune.sh`、`host/vessel-net-tune.service` | `host/`，服務放 `/etc/systemd/system/` | 開機時調整對外網卡的佇列與 UDP 轉送，見「主機的調校」 |
| `host/vessel-probe-watch.sh`、`host/vessel-probe-watch.service`、`host/vessel-probe-watch.timer` | 腳本放 `host/`，服務與計時器放 `/etc/systemd/system/` | 統計打到 AWG 埠、不是使用者的封包，見「探測與掃描的觀察」 |
| `reach-sites.tsv`、`host/vessel-reach.py`、`host/vessel-reach.service`、`host/vessel-reach.timer` | 清單放根目錄，腳本放 `host/`，服務與計時器放 `/etc/systemd/system/` | 每小時檢查這個節點打不打得開常用的網站，見「節點打不開的網站」 |

同樣的對照也寫在 `files.tsv`，加上檔案的權限與變動後要做的事（重建映像、HUP、重啟哪個服務），給 `drift-check.sh` 讀取。新增或搬動檔案時兩邊一起改，`node/test/files-test.sh` 在 `node/` 有檔案沒列進 `files.tsv` 時失敗。

主機上另外有 `server/`（伺服器私鑰與 `HeaderProtectionKey`）、`peers/`、`clients/`、`conf/awg0.conf` 與 `rpz-sub/`（unbound 收到的名單，掛進容器的 `/var/lib/unbound-rpz`），都不進 repo。

## 安裝

需要 Docker 與 Python 3。雲端防火牆只開 AWG 的 UDP 埠，SSH 限定來源。主機的 ufw 設定同樣的規則，雲端防火牆在主控台誤改或換主機時還有一層：預設擋下所有連入，SSH 只接受跳板主機與 Tailscale，AWG 的 UDP 埠全開，Beszel 的 45876 只開給 Tailscale。ufw 的紀錄要關掉（`sudo ufw logging off`）：被擋下的封包裡，大多是使用者經過節點連到網站之後、網站在連線結束後才送回的回程封包，紀錄會留下網站的 IP 與時間，等於把連線的目的地與時間寫進硬碟。

主機的核心要包含 CVE-2026-98432（TCP 握手時處理 IPv4 選項的釋放後使用漏洞）的修正：Ubuntu 26.04 是 `7.0.0-43.43` 起，上游 6.12 系列是 `6.12.113` 起。2026-11-17 確認每台節點都已修正，修正之前用來丟棄帶 IPv4 選項的 TCP SYN 的規則已經拿掉。

```bash
mkdir -p /opt/vessel-node/build /opt/vessel-node/unbound
# 把 Dockerfile、start.sh 放進 build/，unbound/*.conf 與 unbound/vessel.zone 放進 unbound/，其他檔案放在根目錄
cp node.env.example /opt/vessel-node/node.env   # 填上 NODE_IP 與 LISTEN_PORT
bash /opt/vessel-node/setup.sh
```

接著套用主機的調校（見下一節）。

## 主機的調校

雲端映像的預設值是給一般主機用的，VPN 節點要轉送很多人的流量，調整四件事。都可以在線上直接套用，不必重啟容器，使用者不會斷線：

- 對外網卡的佇列改成 `fq_codel`：雲端映像留著 `pfifo_fast`，所有封包排同一個隊。有人大量下載時，其他人的網頁與 DNS 封包會排在後面。`fq_codel` 每條連線各自排隊，短小的封包先過
- 開啟網卡的 `rx-udp-gro-forwarding`：VPN 的 UDP 封包經 Docker 轉送，合併之後每個封包的 CPU 負擔比較低
- `vm.swappiness` 調到 10：容器約佔 0.8 GB 記憶體，大部分是解析器的名單，換到 swap 的話，查詢會突然變慢
- Docker 開啟 `live-restore`（`host/docker-daemon.json`）：Docker 本身升級或重新啟動時，容器繼續執行，使用者不會斷線。沒有開啟的話，系統自動更新 Docker 時，所有人都會斷線。用 `systemctl reload docker` 生效，不必重啟 Docker 或容器

容器設了記憶體 1,600 MB 與 256 個行程的上限（`run.sh`），加入 DNSBunker CTI 之前，解析器載入名單時的高峰約 1.25 GB，CTI 只留託管平台的部分之後約佔 190 MB。裡面失控時不會連累容器外的 SSH、Tailscale 與 Beszel。現有的容器不必重建，用 `docker update --memory 1600m --memory-swap 1600m --pids-limit 256 vessel-node` 直接套用，不會斷線。

容器只取得它實際使用的特權（`run.sh`），沒有 Docker 預設的那一整組：網路相關的 `NET_ADMIN`、`NET_RAW`、`NET_BIND_SERVICE`，unbound 切換使用者用的 `SETUID`、`SETGID`，重新載入解析器用的 `KILL`，以及 `start.sh` 準備 unbound 檔案用的 `CHOWN`、`DAC_OVERRIDE`，並加上 `no-new-privileges`。`amneziawg-go` 處理網路上任何人送來的封包，萬一它被攻破，能用的權限只有這些。`node/test/caps-test.sh` 照 `run.sh` 的參數啟動容器，確認通道、轉送規則、兩個解析器，以及 `awgctl`、`pull-lists.sh` 在容器裡做的事都正常，少了需要的特權就會失敗。容器的檔案系統是唯讀的，節點寫入的東西只在記憶體裡：`/run`（AmneziaWG 的控制 socket、unbound 的 pid 與控制 socket、iptables 的鎖）、`/tmp`（`awgctl` 同步使用者時的暫存檔）與 `/var/lib/unbound`（`start.sh` 每次啟動時產生的 DNSSEC 根金鑰），其他都在掛載的目錄裡。`/var/lib/unbound` 與名單的目錄要屬於映像裡的 unbound 使用者，它的 uid 會隨 Alpine 的套件改變（3.25.1 從 100 變成 101），所以 `run.sh` 啟動前先向映像查詢。目錄不屬於它時，unbound 收到第一筆查詢、更新根金鑰的時候就會結束。萬一容器被攻破，也無法改掉映像裡的程式。改特權或寫入的位置都要重建容器（`run.sh`），所有人會斷線幾秒。

UDP 的 socket 緩衝不用調，`amneziawg-go` 有 `NET_ADMIN`，會自己強制取得它要的大小。連線追蹤表的上限（`nf_conntrack_max`）由 `host/vessel-probe-watch.sh` 調到 262144，見「探測與掃描的觀察」。

```bash
install -m 644 host/99-vessel-node.conf /etc/sysctl.d/99-vessel-node.conf && sysctl --system
install -m 644 host/docker-daemon.json /etc/docker/daemon.json && systemctl reload docker
install -m 644 host/vessel-net-tune.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now vessel-net-tune.service
```

主機商對頻寬有約定上限的節點，在 `node.env` 設 `UPLINK_RATE`（例如 `24mbit`），`vessel-net-tune.sh` 改用 `cake` 把對外網卡限制在這個速率，同樣每條連線各自排隊。節點轉送的流量都會從對外網卡出去一次，所以上傳與下載都受限。改了之後執行 `systemctl restart vessel-net-tune.service`，使用者不會斷線。

確認：`tc qdisc show dev <網卡>` 的第一行是 `fq_codel`（有設 `UPLINK_RATE` 的節點是 `cake`），`ethtool -k <網卡> | grep rx-udp-gro-forwarding` 是 `on`，`sysctl vm.swappiness` 是 10。

## 管理使用者

```bash
awgctl list [--json]                          # 名稱、過濾選項、隧道 IP、最後握手、流量
awgctl add <名稱> [none|malware|ads]          # 由節點產生金鑰，設定檔寫在 clients/
awgctl add-pubkey <ID> <公鑰> - [過濾]         # 入口網站用，金鑰在瀏覽器產生，PSK 從 stdin 讀取
awgctl usage --json                           # 流量計數與介面啟動的時間
awgctl suspend <名稱>                         # 額度用完：peer 下線，金鑰留在節點
awgctl resume <名稱>                          # 恢復暫停的 peer
awgctl throttle on <名稱>                     # 額度用完：限速到上傳、下載各約 2 Mbit/s，仍然連得上
awgctl throttle off <名稱>                    # 恢復全速
awgctl show <名稱>
awgctl remove <名稱>
awgctl inspect on <名稱> <結束時間的 epoch 秒數> <確認碼>  # 開始檢測，最長 8 天，要有那台裝置的確認紀錄
awgctl inspect off <名稱>                     # 立刻停止
awgctl inspect status --json                  # 檢測中的裝置
```

增刪使用者用 `awg syncconf` 套到執行中的介面，不會中斷其他人。會改變設定的指令一次只執行一個（`flock`），入口網站與 worker 同時呼叫時不會配出重複的位址。隧道位址從 `.2` 配到 `.249`，`.250` 到 `.254` 保留給節點自己。位址回收給下一台裝置之前，先清掉核心裡這個位址的連線追蹤（`conntrack`），已建立的 TCP 連線預設保留 5 天，不清的話前一台裝置的回應封包會送到新的裝置。2026-11 之前建置的映像沒有 `conntrack`，會略過這一步，重建映像並執行 `run.sh` 之後生效。每個使用者另外有一個私有的 IPv6 位址（ULA，`fd60:f74e:973c::/64`），結尾的數字跟 IPv4 位址相同，用途見下方防火牆的 IPv6 那一條。

`add-pubkey` 回傳 JSON，內容是設定檔除了私鑰以外的全部欄位（`interface` 與 `peer` 兩組），入口網站在瀏覽器裡補上私鑰組成設定檔。節點上不會留下這個使用者的設定檔。`Jc`、`Jmin`、`Jmax` 與 `I1` 只在客戶端作用，每個使用者各自隨機產生。`I1` 偽裝成 QUIC v1 的 Initial 封包，與節點使用的 UDP 443 一致。開頭幾個位元組符合 QUIC 的格式，DCID 與後面的內容每次握手重新隨機產生，封包大小在 1200 到 1252 位元組之間，依使用者固定。已經建立的設定檔維持原本的 `I1`，重新建立裝置才會換成新的。

`usage --json` 的計數在容器重啟時歸零，`interface_started` 讓呼叫端判斷要不要重新累計。

`suspend` 把 peer 的設定搬到 `suspended/`，`resume` 再搬回來。入口網站把 PresharedKey 交給節點之後就不保存，所以暫停與恢復都在節點上完成。兩個指令重複執行都不會出錯，`remove` 也會清掉暫停中的 peer。`remove`、`suspend`、`resume` 不論 peer 原本在哪裡，都會再套用一次設定，前一次搬了檔案卻套用失敗時，入口網站重試就會補上。`node/test/awgctl-test.sh` 用假的 docker 測試這幾件事。

`throttle on` 在容器的 `VESSEL-THROTTLE`（`FORWARD` 的第一條規則跳過去，第一次用到時建立）替隧道位址加兩條 `hashlimit` 規則，上傳、下載各限 256 KB/s，超過的封包丟掉，TCP 與 QUIC 會自己降速。本機用真的 iptables 與 iperf3 量過，限速後上傳、下載各約 2.75 Mbit/s，UDP 約 2.2 Mbit/s。規則不寫進檔案，容器重啟就沒了，`usage --json` 依位址帶出 `throttled`，入口網站的 worker 每 5 分鐘比對並補回。位址換給下一台裝置之前，`add-pubkey` 與 `remove` 都會清掉它的限速。暫停中的 peer 也能限速，恢復時直接是慢的。

## 入口網站的金鑰

入口網站經 tailnet 用 SSH 呼叫節點，那把金鑰在節點上綁定 `awgctl-remote`，只能執行 `add-pubkey`、`remove`、`suspend`、`resume`、`throttle on`、`throttle off`、`list --json`、`usage --json`、讀取「節點打不開的網站」結果的 `reach --json`，以及讀取「探測與掃描的觀察」每小時紀錄的 `probe --csv`，以及裝置檢測用的 `inspect on`、`inspect off`、`inspect status --json`、`inspect confirms --json`、`inspect ack`，參數數量不對、要開 shell 或執行其他指令都會被拒絕。把 `awgctl-remote` 放到 `/usr/local/sbin/`，root 的 `authorized_keys` 加上：

```
command="/usr/local/sbin/awgctl-remote",restrict,from="<入口網站主機的 tailnet IP>" ssh-ed25519 AAAA... vessel-portal
```

## DNS 與過濾

節點的解析器依使用者建立裝置時選的過濾回應，只處理查詢，不記錄查詢。名單的目標是擋下安全威脅，廣告與追蹤由使用者自己選擇，不做內容管制，規避審查的工具與動態 DNS 不擋。名單裡出現不該擋的網域時，列進排除清單。組合的原則還在定稿。

名單從上游到解析器經過下面幾步：

1. 下載：維護者的主機（`deploy/rpz/build-zones.sh`）每 6 小時（UTC 04:30、10:30、16:30、22:30）下載六份名單，節點不連到上游，上游看到的是維護者主機的 IP。只接受 HTTPS（轉址也是），單一檔案上限 64 MB，同一時間只有一個執行中。165 與數位產業署的名單發布新檔案時會換一個網址，舊網址仍然回應舊的資料，所以每次先到政府資料開放平台查資料集目前列出的檔案。只接受跟 `lists.sh` 的 `SRC` 在同一個主機上的網址，資料集沒有列出那個主機上的檔案時告警。平台查不到時沿用上一次用過的檔案，退回更舊的檔案會讓節點少掉一個月的網域。入口網站的後端（`api/app/blocklists.py`）用同樣的方式下載
2. 轉換：165 的 CSV、數位產業署的 JSON 與 Echap 的網域清單轉成 RPZ，HaGeZi 的名單本身就是 RPZ。每份名單最後都只剩「擋下」的條目（`名稱 CNAME .` 與它的萬用字元）。RPZ 還能回應自訂的位址、放行某個名稱，或依查詢裝置的位址觸發（`rpz-client-ip`），上游的名單被竄改時可以拿來把使用者導到別的網站，或只針對某一台裝置，所以這些條目與 `$INCLUDE` 一律丟掉並計數。轉換的名單另外不收多個網站共用的名稱（`com.tw`、`github.io` 這類），資料集裡一筆錯誤不會擋掉底下所有網站
3. 排除：每份名單都拿掉 `exclude.txt` 列的名稱，見「排除清單」
4. 檢查：下載失敗、內容太短，或 CTI 超過 45 萬個網域時保留上一份，網域沒有變動就不更新。`rpz-zones.conf` 另外替擋惡意網站的五份名單設定 `rpz-action-override: nxdomain`，即使有別的條目通過上一步，回應也只會是 NXDOMAIN。`deploy/rpz/test/` 測試這一步與上一步
5. 去重複：後面的名單拿掉前面已經擋下的條目（`deploy/rpz/dedupe.py`）。unbound 依序比對，第一筆符合就結束，後面重複的條目用不到，拿掉不改變任何回應與計數。2026-11-09 用實際名單比對 4,830 筆，兩個解析位址都沒有差異，條目少 8%（幾乎都在廣告名單），記憶體從 1,108 MB 降到 1,017 MB。任何一份會少掉超過六成時保留上一份並告警
6. 載入：節點的 unbound 透過 Tailscale 只取得變動的部分（IXFR），依查詢進來的位址套用，見「一個 unbound 服務兩種過濾」

入口網站的網域過濾頁（`/dns/`）可以查一個網域在不在名單上。後端（`api/app/blocklists.py`）另外下載同樣的名單放在記憶體裡，每 8 小時更新，排除的網域相同，查詢不經過節點。

| 位址 | 選項 | 名單 |
|---|---|---|
| `10.8.1.1` | 不過濾 | 無 |
| `10.8.1.253` | 擋惡意網站 | [HaGeZi](https://github.com/hagezi/dns-blocklists) Threat Intelligence Feeds（mini），加上 165 與數位產業署停止解析的詐騙網站、Echap 收集的跟蹤軟體網域與 DNSBunker CTI 裡託管平台的部分，其他查詢轉給 Quad9（台北節點是 Cloudflare） |
| `10.8.1.254` | 再擋廣告 | 上面五份，加上 HaGeZi Multi PRO，其他查詢轉給 Quad9（台北節點是 Cloudflare） |

兩個 unbound 都不記錄查詢，開 DNSSEC 驗證，只接受隧道內的查詢。不過濾的 unbound 自行遞迴查詢，開 QNAME 最小化。名單載入後，容器約佔 0.8 GB 記憶體（2026-11-30 三台節點實測，DNSBunker CTI 約 190 MB，依每個網域 1.3 KB 估算），節點至少要 2 GB，並準備 1 GB 以上的 swap，重新載入名單時用量會短暫升高。

### 一個 unbound 服務兩種過濾

`.253` 與 `.254` 由同一個 unbound（`filter.conf`）回應，依查詢進來的位址套用不同的名單，惡意網站與 165 的名單只載入一次（toomore/anoni-net-ws#447）。2026-11-01 以前是兩個 unbound，各載入一份，合併之後記憶體從 338 ＋ 608 MB 降到約 606 MB。

- `interface-tag` 把 `.253` 標成 `malware`、`.254` 標成 `ads`。RPZ 用 `tags:` 限定套用的位址，惡意網站與 165 標 `malware ads`，廣告標 `ads`。測試網址與 Firefox 的偵測網域用 `local-zone-tag`
- 不能寫 `access-control`：unbound 先用來源 IP 比對 `access-control`，比對到就不看介面的設定，標記會失效。所以兩個位址都用 `interface-action: allow`，只有隧道連得到這兩個位址
- 需要 unbound 1.21 以上。1.20.0 經過遞迴的查詢不檢查標記，不過濾的查詢也會被擋（NLnetLabs/unbound#1079），這也是映像改用最新穩定版 Alpine 的原因
- 不過濾的 `.1` 維持獨立的 unbound，只佔約 10 MB。名單更新時有過濾的 unbound 會暫停，獨立出來就不影響選了不過濾的使用者

擋廣告的名單原本用 Multi（Normal），2026-10-31 改成 HaGeZi 建議的 PRO。比對一個家用網路 Pi-hole 近 7 天擋下最多的 300 個網域，Normal 涵蓋其中 16.5% 的擋下次數，PRO 涵蓋 30.3%。Pi-hole 擋下而 PRO 沒有擋的，多半是定位、iCloud、憑證、視訊通話的 STUN 這類擋了會壞掉功能的服務，不適合放在大家共用的服務上。

### 轉發給 Quad9

台北節點連到的 Quad9 在新加坡，所以台北節點的 `node.env` 設 `DNS_FORWARD=cloudflare`，改轉給 Cloudflare 擋惡意網站的 `1.1.1.2`（`unbound/forward-cloudflare.conf`）。Cloudflare 擋下的網域回 `0.0.0.0`，不回 NXDOMAIN。`filter.conf` 只引用 `forward.conf`，三台節點的 `filter.conf` 相同，直接從 repo 複製即可。改了 `DNS_FORWARD` 之後執行 `run.sh`。入口網站寫明各節點轉給誰的地方只有兩處，名單頁的 `lists.quad9.after` 與隱私權政策（`web/src/legal/privacy.*.ts`）提到 Quad9 的那一段，三個語系一起改。其他說明只寫「外部的過濾服務（Quad9 或 Cloudflare）」，不必改。

有過濾的 unbound 比對完名單之後，把其他查詢經 DNS over TLS 轉給 Quad9（`9.9.9.9`）。Quad9 判斷有害的網域回 NXDOMAIN，補上名單涵蓋不到的釣魚網站。不過濾的 unbound 不轉發。

- Quad9 看得到節點的 IP 與查詢的網域，看不到裝置的 IP。TLS 讓節點的主機商與上游業者看不到查詢的內容
- 這個 unbound 仍做 DNSSEC 驗證。Quad9 擋下未簽章的網域時回 NXDOMAIN，擋下有簽章的網域時驗證失敗，回 SERVFAIL，兩者都打不開。拿掉驗證的話，`forward-first` 會把 Quad9 對驗證失敗的網域回的 SERVFAIL 當成故障，改由自己查詢，反而放行偽造的回應
- Quad9 無法連線時（`forward-first`），前面 1 到 2 分鐘的新查詢會逾時，之後改由 unbound 自行遞迴查詢，名單與 DNSSEC 驗證仍然有效
- `tls-cert-bundle` 只在 unbound 啟動時讀取，第一次加上轉發時要重啟有過濾的 unbound，`pkill -HUP` 不會生效，查詢會退回自行遞迴：`docker exec vessel-node sh -c 'kill "$(cat /run/unbound-filter.pid)"'`，`start.sh` 在 2 秒後重新啟動它
- 裝置清單的擋下次數只算名單擋下的，Quad9 的 NXDOMAIN 看起來跟一般的網域不存在相同，無法分開計數
- Quad9 誤擋時，在 `unbound/forward-quad9.conf` 替該名稱加一個 `forward-zone`，轉給不過濾的 `9.9.9.10@853#dns10.quad9.net`，並列進名單頁的排除的網域
- 入口網站的查詢（`api/app/blocklists.py`）同時問 `9.9.9.9` 與 `9.9.9.10`，只有前者回 NXDOMAIN 時，判定為 Quad9 擋下

### 165 停止解析的涉詐網站

台灣的電信業者依《詐欺犯罪危害防制條例》第 42 條，對刑事警察局列管的涉詐網站停止解析，HiNet 的 DNS 對這些網域回封鎖頁的 IP。連上 Vessel 之後查詢改走節點的解析器，少了這層保護，而 HaGeZi 的名單幾乎沒有收這些網域（2026-10-31 比對 8.6 萬個網域，完整的 TIF 只涵蓋 0.2%）。所以兩個有過濾的解析器另外載入這份名單（toomore/anoni-net-ws#446）。

- 來源是警政署在政府資料開放平台公布的[165反詐騙諮詢專線_遭停止解析涉詐網站](https://data.gov.tw/dataset/176455)，政府資料開放授權條款第 1 版，CSV 格式，不定期更新，資料約落後一個月
- 維護者的主機（`deploy/rpz/lists.sh`）下載 CSV，取出網域，清掉前面的協定與雜字，格式不對的捨棄，產生 `tw165` 這份名單。每個網域連同子網域回 NXDOMAIN，上層網域也在名單上的網域就不再列出，2026-10-31 的 8.6 萬個網域因此剩 6.5 萬個。清單裡沒有短網址、免費架站平台這類共用的上層網域，只有它們底下的子網域，擋子網域不會波及其他網站
- 開 `rpz-signal-nxdomain-ra`，擋下的次數算進詐騙與惡意網站
- 兩個解析器各多約 80 MB 記憶體（2026-10-31 在 unbound 1.25 實測，去掉重複之前是 110 MB）
- 名單只照資料集的內容，資料集刪掉的網域，下次更新時就不再擋

### 數位產業署停止解析的詐騙購物網站

數位發展部數位產業署是 TWNIC DNS RPZ 的可信任通報機構，受理電商通報的一頁式詐騙購物網站，多半冒用台灣的電商與金流業者。清單公布在政府資料開放平台的[數位產業署聲請詐騙網域名稱停止解析網址清單](https://data.gov.tw/dataset/165027)，JSON 格式，2026-11-01 有 1,734 筆，從 2023 年 6 月到 2026 年 10 月。165 的名單只涵蓋其中 11%，HaGeZi 的 TIF 約 1%，沒被涵蓋的網域約 15% 還能解析（toomore/anoni-net-ws#448）。

- 維護者的主機跟 165 的名單用同一段程式轉成 `twmoda` 這份名單，清理、去重複的方式相同，擋網域與子網域
- 「網域名稱」欄有打錯字的情況，例如詐騙網址是 `laobeibi.shop`，網域欄寫 `aobeibi.shop`。網域欄跟「偽冒網址」的主機一致，或是那個主機的上層網域時才用網域欄，兩者都合法卻不一致時只用網址的主機，避免擋到打錯字的無關網域（2026-11-01 有 3 筆）
- 伺服器擋下 Python 預設的 User-Agent，入口網站下載時要帶自己的 User-Agent，`curl` 不受影響
- 開 `rpz-signal-nxdomain-ra`，算進詐騙與惡意網站，記憶體約 2 MB

### 跟蹤軟體

跟蹤軟體（stalkerware）裝在別人的手機上，把位置、訊息與通話送到裝的人那裡，常見於親密關係暴力。法國的 Echap 協會整理這類 App 連線的網域，公布在 [stalkerware-indicators](https://github.com/AssoEchap/stalkerware-indicators)，授權是 CC BY 4.0，使用時要標明出處。

- 維護者的主機下載 `generated/hosts`，跟 165 的名單用同一段程式轉成 `stalkerware` 這份名單，擋網域與子網域。2026-11-08 有 929 個網域，去掉上層網域已經涵蓋的之後剩 639 個
- Firebase、S3、CloudFront 上的名稱各自屬於一個 App，擋了不影響同一個平台上的其他服務。Azure App Service 的兩個共用前端（`waws-prod-blu-247`）是其他網站也會指向的名稱，列進排除清單
- Quad9 也採用 Echap 的名單。2026-11-08 比對還能解析的 520 個網域，Quad9 擋下 484 個，沒擋的 35 個多半是這些 App 的官網，節點的名單補上這些
- Quad9 擋下的不會算進裝置的擋下次數，節點自己的名單開 `rpz-signal-nxdomain-ra`，算進詐騙與惡意網站。之後要提醒使用者裝置可能被裝了跟蹤軟體時，需要這份計數
- 記憶體約多 0.8 MB（2026-11-08 用 Alpine 3.24 的 unbound 實測）

### DNSBunker CTI

[DNSBunker/CTI](https://github.com/DNSBunker/CTI) 公開確認活躍的惡意網域，包括釣魚、惡意程式散布、詐騙與假店，託管平台只收個別主機名，授權是 GPL-2.0-only。Vessel 原有的名單對託管平台上的釣魚網站涵蓋不足，DNSBunker CTI 收錄了其中許多個別主機名。

- 只使用託管平台上的子網域，也就是 Public Suffix List 私有區段底下的名稱，2026-11-12 約 12 萬個網域。整份名單的大小變動很大：repo 的紀錄從 4 萬到 75 萬個網域，維護者預期會增長到 120 萬個（[DNSBunker/CTI#3](https://github.com/DNSBunker/CTI/issues/3)），2026-11-12 改成排除 HaGeZi TIF 已有的網域、只收流量排名前 1,000 萬名的網域，當天從 36.6 萬降到 13 萬，重建後回到 34.7 萬。託管平台又是其他名單最弱的地方
- 名單其他的部分（自有網域，2026-11-12 約 22.7 萬個）補得上缺口，也有代價，目前不使用。2026-11-08 到 11-12 新出現的釣魚網站，OpenPhish 回報的自有網域一天後擋下的比例會從 66% 到 90%，phishunt.io 從 65% 到 87%。代價是約多 300 MB 記憶體（依每個網域 1.3 KB 估算），而且 Tranco 前 10 萬名有 137 個在名單上，多半是廣告、推播、博弈與轉址網域。等名單在新規則下穩定之後重新量測
- `lists.sh` 的 `CTI_MAX_NAMES` 預設是 0，只用託管平台的部分。設成一個數字時，名單在這個數量以內就使用整份，超過時退回託管平台的部分。入口網站的查詢（`api/app/blocklists.py` 的 `CTI_MAX_NAMES`）要設成相同的值
- 名稱本身是公開後綴的不收（`com.tw`、`pages.dev` 這類，主機每次產生名單時下載 Public Suffix List，存成 `suffixes.txt` 與 `platforms.txt`，下載失敗時沿用上一份）。不在公開後綴清單上的共用網域列在排除清單，2026-11-12 評估整份名單時加了 25 個
- 託管平台的部分在 2026-11-12 比對 Tranco 前 10 萬名與 Citizen Lab 的測試清單（global、tw、hk、cn、jp、sg，3,621 個網站），都沒有命中
- 維護者的主機（`deploy/rpz/`）下載 `domains.txt`，跟 165 的名單用同一段程式清理，產生區域檔，由 NSD 提供。節點的 unbound 跟其他名單一樣透過 Tailscale 訂閱（`unbound/rpz-zones.conf`，從 `rpz-zones.conf.example` 產生，主伺服器的位址放在 `node.env` 的 `RPZ_PRIMARY`）。兩個過濾選項都載入，開 `rpz-signal-nxdomain-ra`，算進詐騙與惡意網站
- 主機在 UTC 04:30、10:30、16:30、22:30 產生名單，節點 7 分鐘後用 `auth_zone_transfer` 取得變動的部分（IXFR）。上游建議每 1 到 6 小時取用，這份名單一小時變動約一千筆。2026-11-08 在東京節點實測，3,336 個網域的變動讓有過濾的解析器暫停約 1.5 秒，查詢沒有失敗，整份重新載入要 12 秒。NOTIFY 被 unbound 拒絕，所以由節點主動取得
- 主機無法連線時，節點繼續用手上的名單，unbound 把名單存在 `/var/lib/unbound-rpz`，重啟不必重新傳送
- 2026-11-08 用 Alpine 3.24 的 unbound 實測，38 萬個網域約多 485 MB 記憶體，更新時峰值沒有升高。2026-11-12 同樣的方式，只用託管平台的 12 萬個網域是 166 MB。筆數上限是 45 萬個網域，超過就保留上一份，低於 5 萬個網域也一樣
- 第一次加入時不能用 HUP，HUP 會讓所有名單重新載入，記憶體高峰可能超過容器的上限。把 `filter.conf`、`rpz-zones.conf` 複製到節點，再用「轉發給 Quad9」一節的指令只重啟有過濾的 unbound
- 涵蓋率的量測與上游的確認，記錄在維護者的內部研究

### 排除清單

少數不該擋的網域列在 `exclude.txt`，每一行寫明理由，維護者的主機產生每份名單時都會拿掉。公開的清單讓任何人都可以檢查這些決定。

- 只排除那個名稱本身。底下的名稱仍然留在名單上，上層網域在名單上時仍然會擋到它
- 改了之後複製到維護者主機的 `/srv/vessel-rpz/exclude.txt`，下一次產生名單就會生效，節點接著取得變動的部分，不必重建映像或重啟容器
- 入口網站的查詢讀 `api/app/blocklist_exclude.txt`，內容要相同，後端的測試會比對

### 擋下次數

裝置頁顯示每台裝置本月有幾次查詢被名單擋下，擋惡意網站的裝置只算惡意網站的名單，擋廣告的裝置兩份名單都算。節點只計數，不記錄網域。2026-10-31 以前廣告名單擋下的不算，使用者開了最高的過濾卻只看到個位數，以為過濾沒在運作。

兩份名單分開計數，每月的防護成績單（toomore/anoni-net-ws#445）要分別列出「詐騙與惡意網站」與「廣告與追蹤」：

- 惡意網站的名單開了 `rpz-signal-nxdomain-ra`，擋下的回應是清掉 RA 旗標的 NXDOMAIN，一般的回應不會這樣。`start.sh` 的 `VESSEL-BLOCKED` 用 `u32` 比對 DNS 標頭
- 廣告的名單用 `rpz-action-override: cname`，擋下的回應是指向 `blocked.vessel.` 的 CNAME，這個名稱由 `filter.conf` 的 `auth-zone`（區域檔 `vessel.zone`）回 NXDOMAIN，不會往外查。2026-11-10 以前用 `local-zone`，它只回應裝置直接查詢的名稱，unbound 跟著 CNAME 解析時不會用到，每次快取過期就把 `blocked.vessel.` 送給 Quad9 查詢一次（#242）。`auth-zone` 在跟著 CNAME 解析時也會用到。`vessel.` 沒有簽章，`filter.conf` 另外設 `domain-insecure: "vessel."`，否則 DNSSEC 驗證會向根伺服器查 `vessel.` 的 DS，回應變成 SERVFAIL。`VESSEL-ADS` 從第 41 個位元組開始比對：有些裝置收到 CNAME 之後會再查一次 `blocked.vessel.` 本身，這時名稱在問題區段的開頭（第 40 個位元組），從第 41 個位元組開始比對就不會把同一次擋下算兩次。2026-10-31 的東京節點上，這類回應佔了 `VESSEL-ADS` 的三分之二。`VESSEL-ADS` 用 `string` 比對回應裡的這個名稱

兩條 chain 都是每個隧道位址（`.2` 到 `.249`）一條規則，只累計封包數。兩份名單都有的網域，`.254` 先比對惡意網站的名單，只算在惡意網站那邊。

兩個解析器開了 `extended-statistics`，`unbound-control -c /etc/unbound/conf.d/filter.conf stats_noreset` 的 `num.rpz.action.*` 是兩種過濾合計擋下的次數，`rpz-nxdomain` 是惡意網站與 165，`rpz-cname-override` 是廣告，用來比較換名單前後的差別，沒有網域也不分裝置。

`awgctl` 把位址配給新的 peer 時歸零兩條規則，`usage --json` 依位址帶出 `blocked` 與 `blocked_ads`。計數跟著位址走，暫停與恢復不會歸零，容器重啟時歸零，入口網站的 worker 用跟流量相同的方式換算成增量。改了 `start.sh` 要重建映像再執行 `run.sh`，所有人會短暫斷線。只是新增規則時，可以用 `docker exec vessel-node iptables ...` 在運作中的容器照 `start.sh` 加上，再重建映像讓下次啟動也有。

入口網站的 `/dns/` 有即時檢測，讓使用者確認目前生效的過濾。四個測試網址 `vessel-dns-0` 到 `vessel-dns-3.anoni.net` 是真的網域，解析器用 `local-zone ... always_nxdomain` 依位址藏起其中幾個：

| 測試網址 | 不過濾 | 擋惡意網站 | 再擋廣告 |
|---|---|---|---|
| `vessel-dns-0` | 正常解析 | 正常解析 | 正常解析 |
| `vessel-dns-1` | 回 NXDOMAIN | 回 NXDOMAIN | 回 NXDOMAIN |
| `vessel-dns-2` | 正常解析 | 回 NXDOMAIN | 回 NXDOMAIN |
| `vessel-dns-3` | 正常解析 | 正常解析 | 回 NXDOMAIN |

兩個解析器的快取至少保留 5 分鐘（`cache-min-ttl: 300`），記錄過期後先用舊的答案回應、同時在背景更新（`serve-expired`，最多再用一天）。很多網站的 TTL 只有一分鐘上下，原本快取幾乎留不住，2026-10-29 東京擋廣告的解析器命中率只有一半。代價是網站換了 IP 時，最多 5 分鐘或多一次查詢會取得舊的位址。

有過濾的兩個位址另外對 `use-application-dns.net` 回 NXDOMAIN。這是 Firefox 的偵測網域，Firefox 每次啟動與切換網路時查詢它，查不到就關掉預設開啟的 DNS over HTTPS，查詢才會繼續經過 Vessel、讓過濾生效。不過濾的解析器不回應這個訊號，因為它的意思是「這個網路有過濾」。使用者手動指定其他安全 DNS 服務時不受影響，過濾仍然不會生效。

改了 `unbound/*.conf` 之後，用 `deploy.sh` 放到節點的 `/opt/vessel-node/unbound/`，它會用 `docker exec vessel-node unbound-checkconf /etc/unbound/conf.d/filter.conf` 檢查，通過之後在節點上執行 `docker exec vessel-node pkill -HUP -x unbound` 重新載入。`filter.conf` 引用的 `vessel.zone` 與 `forward-*.conf` 由 `deploy.sh` 一起放上去，`forward.conf` 的連結由 `run.sh` 建立，還沒執行過這一版 `run.sh` 的節點先用 `ln -sfn forward-quad9.conf /opt/vessel-node/unbound/forward.conf` 補上（台北是 `forward-cloudflare.conf`）。少了其中任何一個，unbound 在 HUP 時會結束，補上檔案之前無法重新啟動，`.253` 與 `.254` 都停止回應，`unbound-checkconf` 可以事先發現。設定檔是掛進容器的，不必重啟容器，VPN 連線不會中斷。HUP 會讓兩個解析器同時重讀名單，載入期間不回應查詢，2026-10-29 在東京實測擋廣告的解析器停了一兩分鐘，所以先寫一筆服務狀態紀錄。

名單更新時不用 HUP。`pull-lists.sh` 先比對序號，主機比較新的名單才用 `unbound-control auth_zone_transfer` 取得變動的部分，這個指令會略過序號檢查，沒有變動的名單也照樣傳送，六份一起約中斷 10 秒。有過濾的解析器有一個只在容器內的控制 socket（`/run/unbound-filter.ctl`）。傳送期間 `.253` 與 `.254` 會暫停一下，2026-11-09 在東京實測，廣告名單增減 2,500 個網域約 0.5 秒，CTI 的一般變動約 1.8 秒，不過濾的 `.1` 照常運作。主機無法連線時，節點繼續用手上的名單，unbound 把收到的名單存在 `/var/lib/unbound-rpz`，重啟不必重新傳送。

### 解析器的自動恢復

兩個解析器停止時，`start.sh` 在 2 秒後重新啟動，一分鐘內又停止的話，間隔每次加倍，最長一分鐘。因為錯誤停止的次數、時間、結束碼與 unbound 給的原因記在容器裡的 `/run/resolver-none.exits` 與 `/run/resolver-filter.exits`，各留最近 20 筆，只在記憶體裡，容器重啟就消失。unbound 的輸出只保留 `fatal error` 這一種，內容是檔案、位址或記憶體的問題，其他一律丟棄，不含查詢的網域。用 `kill` 或 `unbound-control stop` 停止的不計入。

```bash
docker exec vessel-node sh -c 'cat /run/resolver-*.exits'     # 次數、時間（UTC）、結束碼、原因，結束碼 137 是被強制結束，多半是記憶體不足
```

次數由 `awgctl usage --json` 的 `totals` 帶到入口網站（`resolver-exits`），`deploy/health_warn.py` 在第一次出現時推播，之後次數每多一倍再推一次。

## 容器內的防火牆

VPN 使用者只能上網：

- 轉送的預設政策是 DROP，只放行隧道到網際網路
- 使用者之間不能互連
- 連不到私有網段、`169.254.0.0/16`（雲端主機的中繼資料服務）、`100.64.0.0/10`、`127.0.0.0/8`、多播，以及節點自己的公開 IP。沒有擋的話，使用者可以經 Docker 閘道碰到主機的 SSH，繞過雲端防火牆
- 對外的 TCP 25 回 reset
- 每台裝置最多同時 2,000 條連線（`start.sh` 的 `DEVICE_FLOWS`），超過時新的連線立刻被拒絕，已經建立的不受影響。一台裝置失控或被控制時，塞不滿所有裝置共用的連線追蹤表。2026-11-07 到 11-08 在三台節點量測 24 小時，沒有裝置超過 500 條，曾超過 200 條的只有新加坡的兩分鐘。只累計整個節點被拒絕的次數，用 `awgctl p2p` 讀，不分裝置
- 從隧道連到容器本身只放行 53 埠，以及 `10.8.1.1` 的 TCP 443（檢測的確認頁，見下方「確認頁」）。443 只對確認頁監聽的位址開放，之後在 `.253`、`.254` 等其他位址開了 443 的服務也不會被放行
- P2P 只計數、不擋：每條連線最前面 4 個封包裡，符合 BitTorrent 特徵（沒有加密的握手，TCP 與 uTP 都算、DHT 查詢、UDP 與 HTTP tracker 的請求）的封包數，記在 `VESSEL-P2P`，另外 `VESSEL-NEW` 記新連線的總數當作對照。符合的連線在連線追蹤上做記號，之後這條連線往返的每個封包都把位元組數記進 `VESSEL-P2P-BYTES` 的 `bt-up-bytes`（裝置送出）與 `bt-down-bytes`（送往裝置），看得出 BitTorrent 傳了多少資料。都是整個節點的總數，不分裝置，容器重啟時歸零，用 `awgctl p2p` 讀。`awgctl usage --json` 的 `totals` 也帶著這些計數，入口的 worker 每 5 分鐘讀用量時一起存下，計數大於 0 時 `deploy/health_warn.py` 推播。加密的握手看不出來，所以數字是下限
- IPv6 一律拒絕：從隧道進來的 IPv6 不轉送、也不進容器，回 ICMPv6 的拒絕讓 App 立刻改用 IPv4。節點沒有 IPv6 的對外連線，但每個使用者仍然要有一個 ULA 位址。設定檔只有 IPv4 位址時，iOS 即使在 `AllowedIPs` 寫了 `::/0` 也不會把 IPv6 送進隧道，有 IPv6 的網站會繞過 VPN 直接連線（2026-11-03 在 iPhone 上用連線檢測發現）。有了 ULA，作業系統連網際網路上的位址時會優先選 IPv4（RFC 6724），IPv6 被送進隧道後拒絕，不會外洩。要拒絕而不是丟棄，轉送的封包才會經過 `FORWARD`，所以 `run.sh` 開了 `net.ipv6.conf.all.forwarding`，`FORWARD` 的預設政策仍然是 DROP

## 裝置檢測

開啟檢測的裝置，封包會複製到 NFLOG 群組 42，規劃見 toomore/anoni-net-ws#480。沒有開啟的裝置沒有任何規則，封包不會被複製。

每條連線前 12 個封包完整複製，TLS 與 QUIC 的 hello 要完整才讀得到伺服器名稱，之後每個封包只取前 128 位元組，內容不會離開節點。實測下，傳出去的資料量比完整封包少了 91% 到 97%，封包表頭算出的流量跟完整封包相同。

規則寫在 `mangle` 表的 `PREROUTING` 與 `POSTROUTING`，以通道位址比對。幾個會影響隱私的地方：

- 每條規則帶著自己的結束時間（`-m time --datestop`），入口網站連不上節點時也會停止
- `remove` 刪除裝置前先清掉規則，`add` 與 `add-pubkey` 配發位址時再清一次。通道位址會重複使用，沒有清掉的話，下一個取得這個位址的裝置會被複製
- 清除失敗時 `remove` 與新增都會中止，不會留下規則繼續執行
- 規則存在容器的防火牆裡，容器重新啟動（`run.sh`、Docker 或主機重開機）時會消失。確認碼開始檢測時就用掉了，入口網站無法再開始一次，所以節點自己記下它接受過的檢測：`awgctl inspect on` 加上規則之後，在 `/opt/vessel-node/inspecting/` 寫下一個以通道位址命名的檔案，內容是結束時間，只有 root 能讀。`awgctl inspect restore` 依這些紀錄把規則照原本的結束時間加回去，`vessel-inspect-restore.timer` 每分鐘執行一次，`run.sh` 重建容器後也立刻執行一次，所以重啟最多漏掉約一分鐘
- 把封包送到分析主機的 `vessel-inspect-stream` 用 `nsenter` 進入容器當時的網路空間讀取。容器重建或重新啟動之後，網路空間是新的，舊的那個不再有封包，也不會自己結束。所以它每 15 秒確認一次容器的行程，換過了就結束，由 systemd 在 15 秒後重新連上新的網路空間
- 恢復只用節點自己的紀錄，不會開始節點沒有核對過確認碼的檢測，也不會延長結束時間。已經過了結束時間、位址已經沒有裝置，或內容讀不懂的紀錄會被刪除。清除規則的地方（`inspect off`、`remove`、位址配給新的裝置）都會一起刪除紀錄。在有紀錄之前就開始的檢測，`restore` 會先依正在執行的規則補上紀錄

`host/vessel-inspect.conf` 放到 `/etc/modules-load.d/`，開機時載入 `xt_time`、`xt_connbytes`、`nfnetlink_log` 與 `xt_NFLOG`，容器沒有權限自己載入模組。

恢復用的計時器：

```bash
install -m 644 host/vessel-inspect-restore.service host/vessel-inspect-restore.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now vessel-inspect-restore.timer
```

### 確認頁

開啟檢測時要在該裝置上打開確認連結並按下確認，只知道帳號號碼的人無法遠端開啟。`host/vessel-inspect-confirm.py` 只聽通道內的 `10.8.1.1:443`，節點用連線的通道位址判斷是哪台裝置，WireGuard 不允許 peer 用別人的位址傳送。

打開連結只顯示說明與「確認」按鈕，按下之後才留下紀錄。按鈕送出的表單帶著這一頁才有的值，其他網站送來的表單不會被接受，頁面也不能被嵌進其他網頁。

確認紀錄放在 `/opt/vessel-node/inspect-confirm/`，每個通道位址一個檔案，內容是確認碼，同一台裝置再確認一次會取代原本的那一筆。入口網站用 `awgctl inspect confirms --json` 讀取，用完 `inspect ack` 刪除，超過 1 小時的自動刪除，裝置移除或位址交給新的裝置時也會刪除。

`awgctl inspect on` 要帶確認碼，節點自行核對那台裝置的通道位址在 1 小時內確認過同一組確認碼，沒有紀錄就不開始。入口網站只負責轉達，裝置沒有確認過的檢測，從入口網站或在節點上手動執行都無法開啟。

每條連線的 TLS 握手與每次讀取限時 10 秒，每個通道位址同時最多 4 條連線，全部最多 128 條。頁面開著超過 30 分鐘再按確認時，要重新打開連結。

服務以 root 啟動，用來進入容器的網路空間、綁定 443 埠與讀取憑證的私鑰，接著換成沒有對應帳號的 UID 61180 才開始回應。裝置送來的內容都由這個使用者處理，它讀不到私鑰，在 systemd 的沙箱裡也只能寫入 `inspect-confirm/`，這個目錄由單元建立並交給它。`node/test/confirm-unit-test.sh` 在 CI 用真的 systemd 檢查這些限制。

網域 `vessel-confirm.anoni.net` 由節點的解析器解析到 `10.8.1.1`。沒有憑證時服務不會啟動，憑證由入口網站自動更新，見 `deploy/README.md` 的「檢測確認頁的憑證」：

- 私鑰由節點產生，不離開節點，每次更新換一把。入口網站用 `confirm-cert csr` 取得申請檔，用 `confirm-cert install` 送回簽好的憑證，用 `confirm-cert status` 讀取起訖時間（`host/vessel-confirm-cert.py`，經 `awgctl-remote`）
- 節點只換上符合全部條件的憑證：名稱是這個網域、配得上剛才產生的私鑰、由系統信任的機構簽發、比目前的那張晚到期。換上之後重新啟動確認頁，確認頁沒有用新憑證回應時就換回原本的
- 憑證與私鑰放在同一個檔案 `/opt/vessel-node/confirm/tls.pem`，一次替換

2027 年以前的名稱是 `confirm.vessel.anoni.net`，憑證是手動放的 `fullchain.pem` 與 `privkey.pem`。`tls.pem` 還不存在時使用這兩個檔案，入口網站也繼續給舊名稱的連結。所有節點都有 `tls.pem` 之後，舊名稱與這兩個檔案可以移除。

## 探測與掃描的觀察

偽裝的連線被認出來之前，常見的跡象是有人模仿或重送使用者的握手，打到節點的 AWG 埠，看伺服器會不會回應。AmneziaWG 對驗證不過的封包一律不回應，這些封包本身不會造成問題，但數量的變化可以提早透露節點被注意到了。

`vessel-probe-watch` 每分鐘把各 peer 目前的端點放進主機上 nftables 的一個集合（`inet vessel_probe`），打到 AWG 埠、來源不在集合裡的封包就計數，來源另外記在一個一小時後過期的集合，只為了計算來源數與來源的大區。每個整點把數字寫進 `/var/lib/vessel-probe/hourly.csv`，然後歸零。檔案裡只有時間、封包數、來源數，以及各大區的來源數（台灣、港澳、中國、日韓、東南亞、其他亞太、亞太以外），來源的 IP 只在核心的記憶體裡，不印出，也不寫入硬碟。大區依 APNIC 公開的配發清單比對 IP 的登記地，清單每週下載一次，存在同一個目錄，下載失敗時沿用舊的，從未下載成功時大區留白。整點當下是某台裝置端點的位址不算進大區，所以大區加起來可能少於來源數。規則只計數、不擋，掛在 Docker 轉址之前，不影響使用者的連線。

```bash
install -m 755 host/vessel-probe-watch.sh /opt/vessel-node/host/
install -m 644 host/vessel-probe-watch.service host/vessel-probe-watch.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now vessel-probe-watch.timer
/opt/vessel-node/host/vessel-probe-watch.sh show    # 最近 48 小時
```

入口網站的 worker 每 30 分鐘透過 `awgctl-remote probe --csv` 讀最近兩週的紀錄（檔案的第一行與最後 336 行），存進後端的 `probe_hours` 保存 400 天，節點換主機之後紀錄仍然留著。後端的 `deploy/health_warn.py` 在數字明顯高於平常時推播，門檻見 `deploy/README.md` 的「節點被探測的數字」。送出去的只有這個檔案，裡面只有總數。

同一份裝置清單也保護這個埠。Docker 用 DNAT 轉送，每個來源都佔一筆連線追蹤，偽造來源的封包可能塞滿追蹤表，讓所有人的新連線失敗。追蹤開始之前，現有裝置的端點直接放行，其他來源共用每秒 2,000 個封包的額度，超過就丟棄並計數，寫進 `hourly.csv` 的 `dropped`。依 UDP 沒有回應時 30 秒的逾時計算，放行的量最多約佔 6 萬筆，低於調高後 26 萬筆的上限（`nf_conntrack_max`，每筆約 320 位元組，用到才佔記憶體）。清單每分鐘更新，換了網路的裝置在下一次更新之前跟其他來源共用額度，通常感覺不到，遇到攻擊時最多等一分鐘。讀不到容器時保留上一份清單，這張表不存在時埠完全開放，這裡出錯不會把人擋在外面。大流量的攻擊在塞滿主機的網路之前就要靠主機商處理，這些規則擋不了。

判讀時要知道：使用者換了網路（例如從 Wi-Fi 換到行動網路），新位址在下一次同步之前送來的握手也會被算進去，所以平常就會有少量的數字。要注意的是突然增加、來源變多，或只出現在某一個城市的節點。兩個城市一起增加，多半是一般的網路掃描。只有一個城市增加的話，再對照那個城市使用者的分布。大區看的是登記地，掃描器與代理可能在任何地方，要看的是某一區持續增加，尤其是有人從同一區連線之後才出現的情況。

2026-11-13 起每小時多記三欄，都把裝置排除在外。`probe_packets` 是真正的探測封包數：每個來源位址自帶封包計數，整點時已經是裝置端點的位址不算，使用者換網路送來的封包就不會混進來（第一週的 `packets` 幾乎都是這種）。`handshake_sources` 是送出長度剛好等於這台節點握手初始封包（AmneziaWG 在 148 bytes 前面加上 S1 個位元組）的來源數，`handshake_china` 是其中登記在中國的數量。一般掃描送的 QUIC 或 DTLS 封包不會剛好是這個長度，有人重送或模仿裝置的握手才會。客戶端最先送出的是模仿 QUIC Initial 的封包，跟一般的 QUIC 掃描分不出來，所以不計。節點更新到這一版時，舊的 nftables 表會重建一次，那一小時的數字從重建時開始算。

這三欄與各大區的來源數排除的裝置，是那一小時內任何一分鐘當過裝置端點的位址，另外記在一個整點清空的集合（`was_peer`）。行動網路常在一小時內替同一台裝置換兩次位址，只看整點當下的端點時，中間那個位址送來的握手會被算成探測。仍然會算進 `handshake_sources` 的裝置有兩種：已經刪除或過期、用戶端還在重試的裝置（節點不接受它的握手，位址不會成為端點，每小時都會算一筆），以及在某個位址停留不到一分鐘的裝置。有使用者在中國時，`handshake_china` 平常就可能大於 0，要看的是它相對於平常的變化，以及其他節點是否同時出現。節點更新到這一版時，表同樣會重建一次。測試在 `node/test/probe-watch-test.sh`，用兩個網路命名空間送真的 UDP 封包。

### 對照用的計數

只看 AWG 埠時，無法區分針對這個服務的探測與整個網路的背景掃描，所以每小時另外記兩組數字當對照（規劃見 toomore/anoni-net-ws#487），各有封包數、來源數與登記在中國的來源數：

- `tcp_packets`、`tcp_sources`、`tcp_china`：打到 AWG 埠同一個埠號的 TCP 新連線。節點在這個埠號只開 UDP，TCP 沒有服務。真正的 HTTP/3 網站通常同時開 TCP 443，想確認偽裝的人可能會連過來。TCP 443 平常就有大量的掃描，要看的是它跟 `handshake_sources` 是否在同一個節點同時增加
- `control_packets`、`control_sources`、`control_china`：打到一個沒有服務的 UDP 埠的封包，代表這台主機不論提供什麼服務都會收到的掃描。埠號寫在 `node.env` 的 `PROBE_CONTROL_PORT`，三台節點用同一個，沒有設定時這三欄留白

兩組都只計新的連線，主機自己送出的查詢所收到的回應不算。做法跟其他欄位相同，來源的位址只在核心的記憶體，整點寫完總數就清空。

### 沒有 Vessel 的對照主機

節點上的對照埠量不到 UDP 443 在整個網路上平常被掃描的程度。同一支腳本可以放在一台沒有 Vessel 的主機上，跟節點同一家主機商、同一個地區，數同樣的東西當背景值。`/opt/vessel-node/node.env` 只要這幾行：

```
LISTEN_PORT=443
PROBE_CONTROL_PORT=<跟節點相同>
PROBE_ONLY=1
PROBE_S1=<節點 interface.conf 的 S1>
```

`PROBE_ONLY=1` 時不讀容器的裝置清單，也不裝保護埠的規則。這台沒有裝置，所有打到 UDP 443 的封包都計數，`handshake_sources` 是長度剛好等於節點握手的來源，也就是巧合的基準。TCP 不計，因為主機可能在同一個埠號提供自己的網站，`tcp_*` 與 `dropped` 留白。安裝只要腳本與計時器：

```bash
install -d /opt/vessel-node/host && install -m 600 node.env /opt/vessel-node/
install -m 755 host/vessel-probe-watch.sh /opt/vessel-node/host/
install -m 644 host/vessel-probe-watch.service host/vessel-probe-watch.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now vessel-probe-watch.timer
```

`vessel-probe-watch.service` 的 `After=docker.service` 在沒有 Docker 的主機上不起作用，不必修改。主機商的防火牆要放行 UDP 443 與對照埠的入站，主機本身的防火牆維持丟棄。入口網站讀取的方式與金鑰的限制見 `deploy/README.md` 的「對照主機」。

AWG 埠、`S1`、`PROBE_CONTROL_PORT` 或規則本身有變動時，下一分鐘執行會發現表是依舊的設定建立的，自動重建一次，那一小時的數字從重建時開始算。

## 節點打不開的網站

有些網站擋國外或機房的 IP。2026-11-08 從三台節點連 43 個常用網站：東京與新加坡節點打不開監理服務網與 momo，台北與新加坡節點打不開 Reddit 與香港郵政，新加坡節點打不開樂天市場，台灣銀行與巴哈姆特動畫瘋在東京與新加坡節點要通過驗證。使用者連上 Vessel 之後遇到這種網站，分不出是 Vessel 斷線還是網站擋了節點，所以每台節點每小時自己測一次，入口網站的服務狀態頁再依網站所在的地區列出各節點打不開的網站。

- 清單在 `reach-sites.tsv`：網站所在的地區（各地都會用到的服務、台灣、香港、澳門、日本、新加坡）、網址，以及只有真正的頁面才有的文字。Vessel 的使用者不只在台灣，所以每個地區都放幾個常用的網站，服務狀態頁依地區分組，讀者看自己那一組即可。驗證頁或封鎖頁也可能回 200，有這段文字才算打得開。從哪裡連都會被 Cloudflare 要求驗證的網站（健保署、博客來、Dcard、Claude）與靠 JavaScript 產生的頁面（TVer、ABEMA）不放進清單，curl 分不出驗證與封鎖
- `vessel-reach.py` 在容器的網路裡用 curl 連，請求從節點的公開 IP 出去，網域用不過濾的 `10.8.1.1` 查，跟使用者的路徑相同，過濾名單擋下的不會被當成打不開。東京節點主機自己的解析器查不到 `web.whatsapp.com`，所以不能直接在主機上連
- 每個網站的結果是打得開（`ok`）、要驗證（`challenge`，瀏覽器可能自動通過）或打不開（`blocked`，逾時、拒絕連線、403、沒有那段文字）。連續兩次打不開才算打不開，一次的慢回應不會出現在頁面上
- 結果寫進 `/opt/vessel-node/reach.json`，入口網站透過 `awgctl-remote reach --json` 讀取，每次的結果保留 48 小時，服務狀態頁畫出近 24 小時、一小時一格的狀態。格子依 UTC 的整點劃分，節點每個整點的 :00 到 :20 之間測一次，所以每格剛好一筆，這一小時還沒測時那一格是空的。只有網站與結果，不涉及任何使用者
- 每天的結果另外依網站累計次數，保存 400 天（`reach_daily`，`python -m app.admin reach`），用來看幾個月下來哪些網站一直擋某個城市的 IP
- 每個網站每小時一個請求，三台節點錯開最多 20 分鐘

```bash
install -m 644 reach-sites.tsv /opt/vessel-node/
install -m 755 host/vessel-reach.py /opt/vessel-node/host/
install -m 644 host/vessel-reach.service host/vessel-reach.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now vessel-reach.timer
systemctl start vessel-reach.service && cat /opt/vessel-node/reach.json    # 立刻測一次
```

## 部署

改了 `node/` 的檔案之後，在維護者的電腦上從 `main` 的 checkout 執行 `deploy.sh`，把 `files.tsv` 列的每個檔案放到節點上的位置，不要只挑改到的檔案複製：

```bash
node/deploy.sh --dry-run <節點的 SSH 別名>...   # 先看會換掉哪些檔案
node/deploy.sh <節點的 SSH 別名>...
```

- 只換檔案，不重建映像、不重啟容器、不重新載入解析器，執行時不會有人斷線。換了 systemd 的檔案時執行 `daemon-reload`
- 最後印出換掉的檔案還需要的步驟（`files.tsv` 的 `after` 欄），例如重建映像或 HUP，在節點上自行執行，會讓使用者察覺的先寫一筆服務狀態紀錄
- `unbound/` 有變動時，在執行中的容器裡用 `unbound-checkconf` 檢查兩個解析器的設定，沒通過就把這次換掉的檔案全部放回原本的版本
- `node/` 有未提交的變動時拒絕執行，節點的 `/opt/vessel-node/REVISION` 記下部署的 commit

`node.env`、`unbound/rpz-zones.conf`、`unbound/forward.conf` 與金鑰這些每台節點各自的檔案不在 `files.tsv` 裡，`deploy.sh` 不會碰到。

## 升級

節點的映像在一台建置主機上建置一次，再載入每台節點。節點只有一核 CPU，還要服務使用者的流量，所以不編譯任何東西。建置主機要是 x86_64，跟節點相同，目前用 tailnet 上的後端主機。`image.sh` 在維護者的電腦上執行，映像經過維護者的電腦從建置主機轉到節點，建置主機不需要登入節點的權限：

```bash
node/image.sh build <建置主機>                  # 建置 checkout 的 node/，印出 Go 與模組的版本和 govulncheck 的結果
node/image.sh push <建置主機> <節點>...         # 只接受已在 origin/main 的 commit，載入成 vessel-node:<commit>
```

`push` 載入之後，比對節點上的映像跟建置主機上的是否相同（每一層的雜湊值、entrypoint 與 commit 的標記），不同就停止。它不動 `vessel-node:latest` 與執行中的容器，最後印出切換的步驟，一次一台、在適合的時間執行：

```bash
docker compose exec api python -m app.admin notices add <城市> restart --minutes 5   # 在後端主機，先公告
docker tag vessel-node:latest vessel-node:pre-<日期>                                 # 在節點，回滾用
docker tag vessel-node:<commit> vessel-node:latest && /opt/vessel-node/run.sh        # 所有人斷線幾秒後自動接回
tools/host-sbom/run.sh <節點>                                                        # 在維護者的電腦，記下新映像的內容
```

### AmneziaWG 的建置

`amneziawg-go` 從上游的原始碼建置，不改原始碼。原始碼經 Go 的模組代理取得，並用 checksum 資料庫驗證，建置時不必連到 GitHub。跟上游自己的建置只差兩件事，都是為了上游還沒跟上的安全修正（amnezia-vpn/amneziawg-go#218）：用仍在支援期的 Go 編譯，以及把 `golang.org/x/crypto`、`x/net`、`x/sys` 升到 `amneziawg-deps/go.mod` 指定的新版本。建置參數照上游的 Dockerfile，建置之前先執行組成 daemon 的每個套件的測試。`awg` 與 `awg-quick` 仍然從官方映像複製。

映像裡的 `/usr/share/vessel-node/amneziawg-go.buildinfo` 記著上游的版本、Go 的版本與每個模組的版本，在節點上用 `docker exec vessel-node cat /usr/share/vessel-node/amneziawg-go.buildinfo` 確認。

`Dockerfile` 寫死幾個版本：上游映像的標籤與 `AWG_VERSION`（兩處要相同，`node/test/awg-version-test.sh` 在不同時失敗，Dependabot 只會改前者）、Go 與 Alpine 的映像。三個 `x/` 模組的版本寫在 `amneziawg-deps/go.mod`，這個模組不會被編譯，只為了讓 Dependabot 看得到它們：有新版時開 PR，有已知漏洞時發出警示，跟 Go 與 Alpine 的映像一樣。`deps.go` 匯入這三個模組，`go mod tidy` 才不會把它們刪掉。Alpine 跟著最新的穩定版，unbound 用它提供的套件。`image.sh` 建置時不用快取，每次都重新執行 `apk upgrade`，取得 Alpine 在同一個次版本內補的安全修正。2026-11-30 以前會沿用快取，11-18 之後 Alpine 補的 OpenSSL 與 expat 因此沒有進到節點的映像。

Dependabot 的 PR 會在 CI 建置節點映像，並執行上游的測試，有問題會在 PR 上失敗。合併之後節點不會自動更新，照上面的步驟 `image.sh build`、執行兩支檢查工具、`image.sh push`，先換一台節點，再換其他台。換 AmneziaWG 的版本時，`AWG_VERSION` 與上游映像的標籤一起改。

2026-11-01 以前直接以 `amneziavpn/amneziawg-go:latest` 為基礎，裡面是 Alpine 3.19，unbound 停在 1.20.0。這一版經過遞迴的查詢不檢查 RPZ 的標記（NLnetLabs/unbound#1079，1.21 修正），合併解析器（toomore/anoni-net-ws#447）需要新版，所以改成最新穩定版的 Alpine，只從官方映像取 AmneziaWG 的程式。2026-11-18 起 `amneziawg-go` 改從原始碼建置：上游用已停止安全更新的 Go 1.25 與舊版的 `x/` 模組，govulncheck 判斷沒有呼叫到已知的漏洞，但掃描工具列出約 60 筆，之後的修正也要等上游更新才能取得。`awg` 只依賴 musl，`amneziawg-go` 是靜態連結。

AmneziaWG 換協定世代時，舊的設定檔可能不相容，要請所有人重新建立裝置。

升級 AmneziaWG 或改了 `Dockerfile` 之後，依序執行 `node/test/awg-params-test.sh`、`tools/dpi-check/run.sh` 與 `tools/handshake-check/run.sh`，兩個工具都用 `Dockerfile` 的 `awg` 階段，也就是從原始碼建置的 daemon。另外重讀「AmneziaWG 的參數」一節列的上游 issue 是否已經修正。

#### 修改原始碼的時機

只控制依賴與編譯環境、原始碼照用上游的做法，涵蓋了目前的安全需求。2026-11-30 評估過 fork 上游，當時還沒合併的 PR 裡，沒有節點非修不可的修正。amnezia-vpn/amneziawg-go#186 用相等的 S 值避開，amnezia-vpn/amneziawg-go#189 已在 `v3.1.20261116` 修正。fork 只改得到節點，使用者用的是官方 App，用戶端的問題修不到。改了協定的話，官方 App 也會連不上。

出現下面任一種情況，再改成修改原始碼：

- 上游公開的漏洞超過一個月沒有修正版本
- 節點需要只改伺服器端的修正，上游一直沒有合併
- 上游停止維護，例如超過半年沒有發行，或 issue 一直沒有回應

到時先把修改寫成 patch 放在 `node/amneziawg-patches/`，由 `Dockerfile` 在取得上游原始碼之後依序套用，不另外維護一份 fork 的 repo。每個 patch 都能單獨審查，上游合併之後刪掉對應的 patch。

### 落差檢查

2026-11-17 以前節點靠手動複製檔案部署，每次只複製改到的檔案，沒被複製的就停在舊版。`drift-check.sh` 依 `files.tsv` 比對節點上的每個檔案跟目前的 checkout 是否相同，權限是否一致，只讀不改：

```bash
node/drift-check.sh <節點的 SSH 別名>...   # 有不同時列出檔案，結束碼是 1
```

比對在節點上的 bash 進行，本機只計算雜湊值與連線，macOS 也能執行。`node.env`、`unbound/rpz-zones.conf`、`unbound/forward.conf` 與金鑰這些每台節點各自的檔案不在比對範圍內。

### AmneziaWG 的參數

`setup.sh` 寫進 `server/interface.conf` 與 `server/client-params.conf` 的共用參數，以及 `awgctl` 替每台裝置產生的參數，有幾個值不能隨意更動。原因是 `amneziawg-go` 有兩個問題，節點目前的版本（`v3.1.20261116`，2026-11-30 確認仍是最新版）只修正了其中一個，我們的值兩個都避開。官方的用戶端 App 內嵌同一份程式，版本通常比節點舊，例如 iOS 版在 2026-11-11 內嵌的是 `v3.1.20260814`，兩個問題在用戶端都還存在。

| 參數 | 值 | 更動的後果 |
|---|---|---|
| `S1` 到 `S4` | 都是 12 | 開著 `RandomTrailers` 時，四個值不相等會讓一部分資料封包被當成壞掉的握手訊息丟掉。回報者量到 3.5% 的封包遺失，上傳從 30 Mbit/s 掉到 0.4 Mbit/s，節點上沒有任何紀錄或計數（[amneziawg-go#186](https://github.com/amnezia-vpn/amneziawg-go/issues/186)）。四個值相等時實測是 0。12 是 Header Protection 需要的最小值 |
| `H1` 到 `H4` | 1、2、3、4 | 有 `HeaderProtectionKey` 時，官方文件建議維持這組值，封包類型由 Header Protection 隱藏。改成範圍會加重上一列的問題，範圍越寬丟得越多 |
| `Jmin`、`Jmax` | `awgctl` 讓 `Jmax` 一定大於 `Jmin` | `Jmin` 大於 `Jmax` 的設定會被接受，下一次握手時程式當掉或要求數 GB 的記憶體（[amneziawg-go#189](https://github.com/amnezia-vpn/amneziawg-go/issues/189)）。`v3.1.20261116` 起改成拒絕這樣的設定，節點不會再因此當掉，用戶端 App 換到這一版之前仍會當掉 |
| `I1` 的 `<r N>` | 長度一定是正數 | 負數同樣會被接受，下一次握手時當掉，同一個 issue。`v3.1.20261116` 起同樣改成拒絕 |

`node/test/awg-params-test.sh` 檢查 `setup.sh` 的共用參數，並讓 `awgctl` 產生 400 組裝置參數逐一檢查，CI 每次都執行。改了這些值而測試失敗時，先確認上游是否已經修正，再決定要不要改測試。

已經安裝的節點不會被 `setup.sh` 的更動影響（已經有 `server/interface.conf` 就中止），共用參數要改的話要所有人重新建立裝置。
