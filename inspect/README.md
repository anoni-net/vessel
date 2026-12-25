# inspect

裝置流量檢測的分析端，規劃見 toomore/anoni-net-ws#480。節點把開啟檢測的裝置的封包送過來，這裡自動分析，分析完就刪除封包，只留下每台裝置的統計與命中名單的項目。

```
節點 awgctl inspect → NFLOG 群組 42 → vessel-inspect-stream → Tailscale → recv.py → spool/ → analyze.py batch → state/
```

| 檔案 | 內容 |
|---|---|
| `recv.py` | 接收節點的串流，切成 spool 檔案，寫完才改成正式檔名 |
| `analyze.py` | 用 Zeek 分析封包、累計到每台裝置，封包隨即刪除，也負責更新名單、輸出結果與清除資料 |
| `zeek/` | Zeek 的映像：官方映像（以 digest 固定）加一層 Debian 套件升級，在分析主機上建置 |
| `systemd/` | 接收服務、每 5 分鐘分析一次的計時器、每小時清除一次的計時器，以及每 6 小時更新名單的計時器 |

節點端的 `node/host/vessel-inspect-stream.sh` 在容器的網路空間讀 NFLOG，由主機上的 `vessel-inspect-send.py` 開連線送出，走主機本來就有的 Tailscale。分析主機關閉連線、當機或斷網時，一分鐘內服務會結束並重新連線。節點的 `node.env` 沒有設定 `INSPECT_SINK` 時，服務不會做任何事。

`recv.py` 只接收 `VESSEL_INSPECT_NODES` 列出的節點，格式是空白分隔的 `<名稱>=<tailnet IP>`。名稱是入口網站裡城市的代號，也是節點連線時第一行報上的名稱（`node.env` 的 `INSPECT_NAME`，沒有設定時是主機名稱）。連線的來源位址不在清單裡，或報上的名稱跟清單裡那個位址的名稱不同，連線會直接關閉，不寫入任何東西。沒有設定 `VESSEL_INSPECT_NODES` 時服務不會啟動。新增節點或節點換主機時，要更新這個清單並重啟 `vessel-inspect-recv.service`。

每個節點同時只有一條連線。節點重新連線時，舊的那一條在分析主機這邊可能還沒有關閉，這時結束舊的連線、把它已經收到的內容寫成完整的檔案，留下新的連線。每個節點等待分析的封包最多 2 GB（`VESSEL_INSPECT_NODE_BYTES`），超過時那個節點的連線會被關閉，等分析消化之後再接收，其他節點不受影響。整個磁碟用到九成時，所有節點的連線都不再寫入。

## 留下什麼

下表是一般檢測留下的內容，研究檢測另外保存加密的封包與紀錄，見「研究檢測」。

| 留下 | 不留下 |
|---|---|
| 每小時的上傳與下載量 | 封包（分析後刪除，失敗 3 次的當下刪除，最多留 1 天） |
| 每個目的地最近 48 次連線的時間，目的地以檢測專用的鑰匙雜湊，鑰匙只在狀態檔，檢測結束時一起刪除 | 這些時間對應到哪個目的地，以及鑰匙以外的任何還原方式 |
| 連往廣告與追蹤服務的流量總數 | 是哪些服務、什麼時候 |
| 連過的網站（以網域計）各自的連線次數、流量、出現的小時、第一次與最後一次的時間 | 完整的主機名稱與網址、是哪個 App |
| 進行中的連線屬於哪個網站與最後出現的時間，連線以檢測專用的鑰匙雜湊 | 連線兩端的位址與連接埠 |
| DNS 查詢的總數、查無此網域（節點的名單擋下的不算）與廣告追蹤的比例 | 查詢過、但沒有連上的網域 |
| 命中名單的網域或伺服器位址、造訪次數、第一次與最後一次的時間、出現過的小時、它同時列在哪幾份名單上，以及跟蹤軟體命中所屬的 App 名稱 | 查無此網域的名稱 |
| 繞過節點 DNS 的次數，包含連往加密 DNS 伺服器的連線數 | Zeek 的紀錄 |
| 沒有加密的網頁連線（明文 HTTP）的次數 | 沒有加密的連線連往哪裡、什麼時候 |
| 使用舊版加密（SSL、TLS 1.0、1.1）的連線次數 | 這些連線連往哪裡、什麼時候 |
| 使用不常見連接埠、嘗試連往區域網路的連線次數，TCP 連線的總數與沒有建立成功的次數 | 是哪些連接埠、連往哪裡、什麼時候 |
| 像是隨機產生、查詢不到的網址，以及可能夾帶資料的查詢次數 | 是哪些名稱 |
| 連往動態 DNS 與常被濫用的代管服務的次數 | 是哪些名稱 |

命中名單的網域以名單上的項目為單位，同一個項目底下的子網域併成一筆。次數以造訪計算，一次造訪會用 A、AAAA、HTTPS 查詢同一個名字，再用 SNI 連線，所以同一個項目距離上一次計入不到 60 秒的紀錄不再計入，不分 DNS、SNI 或 HTTP。出現過的小時以 UTC 記錄，用來分辨只出現一次與反覆出現。每筆命中另外記下它列在哪幾份名單上（`spyware`、`stalkerware`、`malware`、`cti`、`ads`，一定包含自己那份），用實際查詢或連線的名稱逐一比對五份名單，同一個項目底下的子網域與不同批次取聯集。報告用它寫出「也列在廣告與追蹤名單上」，資訊取自名單本身，不另外蒐集資料。跟蹤軟體的命中另外記下它屬於哪個 App（`app`），取自 Echap 的 [stalkerware-indicators](https://github.com/AssoEchap/stalkerware-indicators) 的 `generated/network.csv`，只用 `type` 是網域的列，以比對到的最具體的網域為準，表裡沒有就不記。這份表以 CC BY 4.0 授權，報告頁附上出處。報告每種類別列出次數最多的 30 筆，其餘只留下數量，總次數仍然完整。

系統與私有網路的查詢不計入 DNS 的統計，也不比對名單：`.arpa`（反查、iOS 的 Bonjour 與 DDR）、`.local`、`.localdomain`、`.internal`、`.lan`、`.home`、`.invalid`、`.test`、`.onion`、Tailscale 的 `.ts.net`，以及沒有點的名稱。這些查詢跟裝置連往的網站無關，多半本來就查不到，名稱又會透露使用者自己的網路，留著只會把查無此網域的比例拉高。

跟蹤軟體另外用伺服器位址比對。Echap 的 `network.csv` 除了網域，也列出只知道位址的伺服器（`type` 是 `ipv4` 的列），裝置不查詢名稱、直接連往這些位址時，用名稱比對不到。連線的目的位址在表上就記成一筆命中，名稱是那個位址，`how` 是 `IP`，App 名稱取自同一列。同一台裝置 60 秒內已經有同一類的名稱命中時，位址視為同一次造訪，不另外列出。私有與保留的位址不讀進來，沒有列在表上的位址不留下。只比對跟蹤軟體：惡意網站的 IP 名單收錄大量被入侵的一般主機，P2P 連線會大量誤判，所以不用。

間諜軟體（`spyware`）比對的是 Pegasus、Predator 這類針對特定對象的監控工具，指標取自 [Mobile Verification Toolkit 的 mvt-indicators](https://github.com/mvt-project/mvt-indicators)。它的 `indicators.yaml` 列出每項調查的 STIX2 檔案，`update-lists` 逐一下載，取出網域與 IPv4 位址，寫成 `lists/spyware.csv`（`type,indicator,app`，`app` 是調查的名稱）。索引裡 Echap 的跟蹤軟體已經另外比對，略過不讀。索引只接受 GitHub 上的檔案，路徑裡有其他字元時整份下載失敗。任何一項調查下載失敗時保留上一份，不會只剩一部分。命中跟跟蹤軟體一樣是已知威脅，排在最前面，`app` 記下指標出自哪一項調查，位址也照上一段的方式比對。這些指標是調查公開當時的紀錄，伺服器經常更換，舊的網域也可能換人使用（2026-11-12 約 5,000 個網域裡有 55 個同時列在廣告或跟蹤軟體名單上），報告頁寫明無法據此確認裝置是否被監控，並請使用者聯絡 Access Now 的數位安全求助專線。

繞過節點 DNS 的次數有兩種來源。連往節點以外的 53 與 853 埠算一次。連往加密 DNS 伺服器（DoH，走 443 埠）的連線也算一次，伺服器取自 HaGeZi 的 [Encrypted DNS 名單](https://github.com/hagezi/dns-blocklists)：連線的 SNI 在名單上，或連線沒有 SNI、目的位址在名單的 IP 清單上。位址上有 SNI 而名稱不在名單時不算，那可能是同一台主機上的其他網站。只留下次數，不留下是哪一台伺服器。Apple 自己的解析器與 iCloud Private Relay（`apple.com`、`aaplimg.com`、`icloud.com` 與 `17.0.0.0/8`）也在那份名單上，iPhone 會自行連線，使用者沒有設定可以檢查，所以排除。

每筆命中另外記下被 Vessel 擋下的造訪次數（`blocked`）。節點的過濾名單擋下的查詢，回應裡帶著跟其他回應不同的標記（`blocked_answers()`，跟節點計算擋下次數的方式相同）。一次造訪裡的查詢全部被擋下才算擋下，其中有一筆查詢得到位址，或有 SNI、HTTP、位址的連線，就算沒有擋下，代表裝置從別處取得了位址或已經連上。裝置沒有開啟網域過濾，或網站不在節點的過濾名單上（間諜軟體的指標就不在），次數都是 0。開始計算之前已經在進行的檢測，舊的命中沒有這個欄位，報告也不寫。這個數字不進負責人的摘要。

沒有加密的網頁連線以 Zeek 的 `http.log` 計算，同一條連線的多個請求只算一次，只留下次數。系統自己送出、本來就不加密的連線不算：查詢憑證狀態的 OCSP 與 CRL（第一段名稱是 `ocsp`、`crl` 加上數字，以及 Let's Encrypt、Google 的憑證主機），以及偵測 Wi-Fi 登入頁的連線（`PLAIN_SYSTEM_HOSTS` 與 `PLAIN_SYSTEM_PATHS`）。開始計算之前已經在進行的檢測，報告不寫這一項。這個數字不進負責人的摘要。

使用舊版加密的連線以 Zeek 的 `ssl.log` 計算，看連線最後採用的版本（`version` 是 `SSLv2`、`SSLv3`、`TLSv10` 或 `TLSv11`），每條連線算一次，只留下次數。DTLS 的版本編號不同，不算在內。握手在每條連線前 12 個完整複製的封包裡，截斷不影響。開始計算之前已經在進行的檢測，報告不寫這一項，負責人的摘要也沒有。

連往廣告與追蹤服務的流量跟每小時的流量一樣，用封包 IP 表頭裡的長度加總，依協定、兩端的位址與連接埠對回 Zeek `conn.log` 的連線（`flow_bytes()`）。不用 Zeek 的 `orig_ip_bytes` 與 `resp_ip_bytes`，它們不計入被節點截斷的封包，每條連線只算到前 12 個封包。2026-12-12 用研究檢測的資料比對，一台手機三天半的下載量 Zeek 只算到 81 MB，表頭加總是 5.6 GB。同一份封包裡連接埠被重複使用時，Zeek 有兩筆連線，流量只計入第一筆。連線的名稱依序看 SNI、HTTP 的 Host，沒有時用同一批 DNS 查詢回答的位址對回查詢的名稱，名稱在廣告名單上就計入。查詢在更早的批次、被裝置快取的連線對不到名稱，比例只會偏低。只留下位元組數，報告輸出它占全部流量的比例（`ads_traffic_share`）。選擇擋廣告與追蹤的裝置，查詢在節點就被擋下，比例接近 0 是正常的。開始計算之前已經在進行的檢測，報告不寫這一項，負責人的摘要也沒有。

連往的服務與網站（報告的 `traffic`）列出裝置連過的每個網站，並依服務與類別加總。連線的名稱照上一段的方式取得，用 `tools/research/services.csv`（研究檢測的「連往哪些服務」用的同一份對照表）對到服務：

- 狀態檔的 `sites` 以網域為單位：對照表裡最長的網域，或註冊的網域（`site_of()`），不留完整的主機名稱與網址。每個網域記連線次數、上傳與下載量、出現的小時、第一次與最後一次的時間，最多 5,000 個（`SITES_MAX`）。沒有名稱的連線合成一筆，區域網路與節點的解析器不算
- 檢測期間 `sites` 以明文存在分析主機的狀態檔，結束時整理成加密的報告，`clear` 與 `purge` 刪除。研究檢測同樣會產生一般檢測的報告，所以也有這份狀態檔
- 服務名稱取自對照表，英文與簡體的報告用 `service_en` 與 `service_cn`。對照表沒有的網域各自一列，報告列出流量最多的 200 個（`SITES_LISTED`），其他的寫總數
- 廣告、統計與追蹤包含廣告名單上的名稱，以及對照表裡屬於廣告、統計與防詐的服務。節點擋下廣告名單的裝置，剩下的多半是後者。`ads_traffic_share` 仍然只算廣告名單，報告頁有 `traffic` 時不顯示它。公司名稱取自對照表的 `company` 欄，列出上傳量最多的 5 家（`COMPANIES`）
- 一條連線的名稱只出現在握手的那一份封包，持續很久的影片與通話，在之後的封包裡沒有名稱。2026-12-25 用自測資料量，不處理的話有 35% 的流量對不到網站。所以狀態檔另外記住進行中的連線（`flows`）：兩端的位址與連接埠用檢測專用的鑰匙（`key`）雜湊，只存網域與最後出現的時間，最多 5,000 條（`FLOW_MAX`），超過 1 小時（`FLOW_SECONDS`）沒有出現的在下次分析時清除
- 只供參考，不影響判定，也不進負責人的摘要。開始計算之前已經在進行的檢測，報告沒有這一項。對照表不存在或讀不出來時，每個網站各自一列，其他名單照常比對。`status` 的 `services` 是載入的筆數，部署後用它確認

2026-12-25 之前，報告只列出命中名單的網站，理由是取得別人手機的人可以自行按同意開啟檢測（toomore/anoni-net-ws#480）。維護者決定拿掉這個限制，讓使用者看到自己的裝置連到哪裡。仍然保留的把關是要在那台裝置上打開確認連結並按下確認，以及同意頁與報告頁的提醒。

連線的狀況取自 `conn.log`，連往節點解析器的連線不算：

- 不常見的連接埠：有建立的 TCP 連線（`conn_state` 是 `SF`、`S1`、`S2`、`S3`、`RSTO`、`RSTR`），目的埠不在 `USUAL_TCP_PORTS`（網頁、郵件、推播通知與 XMPP）。只留次數，不留埠號，埠號會透露裝置用來做什麼（遊戲、SSH、BitTorrent），取得裝置的人看得懂。UDP 不算，通話與遊戲的 UDP 連往任意的埠
- 區域網路：目的位址在 `10.0.0.0/8`、`172.16.0.0/12` 或 `192.168.0.0/16`，不論連線的結果，節點會擋下。共用位址空間（`100.64.0.0/10`，Tailscale 也在這裡）、鏈結本地與多播不算。最常見的來源是投影、印表機與智慧家電的 App
- 沒有建立成功：連往區域網路以外的 TCP 連線，`conn_state` 是 `S0`（沒有回應）或 `REJ`（被拒絕）的比例。報告頁在至少 20 次、比例達 20% 時列出（`FAILED_MIN`、`FAILED_SHARE`），門檻是暫定的，等第一份 7 天報告校正

DNS 查詢另外看兩種狀況，系統與私有網路的名稱照上方的規則排除：

- 像是隨機產生、查詢不到的網址：查詢得到「查無此網域」、節點的名單沒有擋下，而且可註冊的那一層標籤（`example.com.tw` 的 `example`）看起來像程式產生的（`random_looking()`：至少 10 個字元、只有英數字、字母很少重複，母音很少或混了 3 個以上的數字）。只看那一層，CDN 的雜湊子網域才不會誤判。報告頁在 10 次以上列出（`RANDOM_NX_MIN`）
- 可能夾帶資料的查詢：TXT 查詢、名稱至少 100 個字元，或有一段標籤至少 50 個字元的查詢。防毒軟體查詢檔案信譽時也會產生這麼長的查詢，報告頁在 20 次以上列出（`CARRY_MIN`）

兩項都只留次數，門檻是暫定的。

動態 DNS 與常被濫用的代管服務取自 HaGeZi 的兩份名單（`lists/dyndns.txt`、`lists/hoster.txt`，`CAUTION_SOURCES`）。它們本身不是惡意的，家裡的 NAS、路由器與一般網站都會用到，所以跟 `SOURCES` 分開載入，不是命中的類別，也不會出現在命中的「同時列在哪幾份名單上」。比對 DNS 查詢、SNI 與 HTTP 的 Host，同一個名單項目 60 秒內算一次造訪，只留次數。

以固定間隔連線的目的地，要跨好幾份 15 分鐘的封包才看得出來，這是唯一跨封包保存目的地的項目，做法如下：

- 每份狀態檔建立時產生一把隨機的鑰匙（`key`），只存在狀態檔，不進報告與負責人的摘要，`clear`、`purge` 刪除狀態檔時一起刪除。開始保存之前已經在進行的檢測沒有鑰匙，這一項不計算
- 只有握手算一次連線：TCP 的 `history` 以 `S` 開頭，或 `quic.log` 的一筆。延續到下一份封包的連線在那份封包沒有握手（2026-11-14 用固定版本的 Zeek 實測，`history` 是 `Dd`），不會被當成新的連線。其他 UDP 不算
- 目的地依序取 SNI、HTTP 的 Host、同一批 DNS 回答的名稱，都沒有時用 IP，用鑰匙算 HMAC-SHA256 之後只留前 32 個字元。系統自己定時連線的服務（`TIMER_SERVICES`，Apple、Google、Microsoft）在雜湊之前就排除
- 每個目的地只留最近 48 次的時間（`TIMER_STARTS`），一台裝置最多 2,000 個目的地（`TIMER_MAX`），超過時不再加入新的，狀態檔記下 `timers_full`
- `steady()` 判斷固定間隔：至少 8 次連線，間隔的中位數在 1 分鐘到 6 小時之間，七成的間隔落在中位數的 ±15% 以內。用中位數，裝置睡了一晚也不影響判斷
- 報告只輸出目的地的數量與間隔的中位數（分鐘），報告頁有 1 個以上就列出（`TIMERS_MIN`），門檻是暫定的

長時間的背景連線沒有做。通訊軟體與推播通知本來就會保持連線好幾個小時，幾乎每支手機都會有，沒有可靠的方法跟監控軟體區分。之後要做，可以沿用同一把鑰匙。

連線與查詢的這八項放在報告的「其他觀察」，有發現時才列出，不影響判定，也不進負責人的摘要。開始計算之前已經在進行的檢測，報告不寫這幾項。

流量由封包表頭的長度計算，封包被截斷時仍然準確。Zeek 的流量統計不計入截斷的封包，TCP 與 QUIC 都會大幅低估，所以不用。

Zeek 的一列紀錄算在哪台裝置，除了看紀錄裡發起連線的位址，還要封包檔裡有那個位址為這條連線送出的封包（`borne_out()`，用 `flow_bytes()` 從 IP 表頭算出的位元組數）。Zeek 判斷誰發起連線不只看誰先送：從伺服器常用的埠送出的封包會讓它把兩端對調，VXLAN、Geneve、GRE、IP-in-IP 這類封裝裡的封包會被當成內層位址之間的連線（2026-12-16 用固定版本的 Zeek 與合成的封包確認，`Tunnel::max_depth=0` 關不掉）。只看紀錄的話，一台裝置送出的封包可以算進同一個節點上另一台受檢裝置的報告。封裝裡的連線一律不算，TCP 與 UDP 以外的紀錄也不算。回答落在下一份封包的 DNS 查詢，那一列跟著不算，查詢本身已經算在前一份。

分析只看 IPv4。節點不轉送通道裡的 IPv6（`node/README.md` 的「IPv6 一律拒絕」），裝置經過 Vessel 的連線都是 IPv4。

入口網站取得的報告用使用者瀏覽器產生的公鑰加密（`report --seal`），入口網站的資料庫存的只有密文。公鑰有新舊兩種，兩種格式並存：

- 新的是 age 的後量子公鑰（`age1pq1` 開頭，共 1959 字元，ML-KEM-768 與 X25519 的混合），用來防範有人現在錄下密文、等量子電腦可用時再解開。分析主機用 age 命令列加密，輸出 `{"v": 2, "age": "<age 檔案的標準 base64>"}`，解開之後是 UTF-8 的 JSON `{"kind": "report", "data": <報告>}`
- 舊的是 44 字元 base64 的 X25519 公鑰，給改版之前產生鑰匙的瀏覽器，照原本的方式加密（X25519、HKDF-SHA256、AES-256-GCM），輸出 `{epk, iv, ct}`。資料庫裡舊格式的報告照常在檢測結束後保存 7 天，到期刪除

公鑰是 `age1pq1` 開頭時，age 找不到或版本低於 1.3.0 會直接報錯結束，不會改用舊格式，也不會輸出明文。age 的路徑取 `VESSEL_INSPECT_AGE`，沒有設定時用 `PATH` 上的 `age`，第一次遇到後量子公鑰時用 `age --version` 確認版本。

團體的負責人提出、成員同意的檢測，另外替每位負責人產生一份摘要（`summary --seal`，規劃見 toomore/anoni-net-ws#483），用負責人瀏覽器產生的公鑰加密，格式跟報告一樣依公鑰的種類決定。摘要只有判定（`clean`、`check`、`threat`，跟報告頁的判定相同）、命中的類別與嚴重程度，以及涵蓋率（有連線的小時數與總小時數），不含網域、次數、出現的時段、第一筆與最後一筆資料的時間，以及流量。後量子格式用明文的 `"kind": "summary"` 區分，瀏覽器解開之後要確認 `kind`。舊格式的 HKDF `info` 用 `vessel-inspection-summary`，跟報告分開。兩種格式的摘要都無法被當成報告打開。

檢測開始時，入口網站用 `start` 交出這次檢測的公鑰：報告的一把，以及每位負責人摘要的各一把（最多 16 把）。`start` 先刪除那個通道位址原本的結果，再把公鑰存在狀態檔旁邊的 `<位址>.keys`。之後 `report --seal` 與 `summary --seal` 只接受當時交出的公鑰，報告的公鑰不能用來取摘要，負責人的公鑰也不能用來取報告，其他的公鑰一律拒絕。公鑰只有再一次 `start` 才會更換，而 `start` 會清掉已經累計的結果。`/etc/vessel-inspect.env` 的 `VESSEL_INSPECT_REQUIRE_KEYS=1` 讓沒有 `.keys` 的結果不加密給任何公鑰，例如 `clear` 之後又收到封包時。分析主機都要設定這一項（正式的分析主機在 2026-12-23 打開），沒有設定時，沒有 `.keys` 的結果用指令帶的公鑰加密，那是入口網站改用 `start` 之前的做法。

`clear` 刪除某台裝置的結果與公鑰，通道位址重複使用時，新的檢測要從空的開始。

## 研究檢測

研究檢測讓維護者判讀名單以外的異常（規劃見 toomore/anoni-net-ws#535）。維護者判讀之後寫給使用者的報告，內容與寫法見 `tools/research/REPORT.md`。標成研究檢測的裝置，每份封包分析完、刪除之前，另外取出那台裝置雙向的封包（照節點截斷後的樣子）與 Zeek 對它的紀錄，壓縮之後用維護者的公鑰加密，寫進 `research/<ID>/`。主機上只有密文，加密前的內容只在分析當下的記憶體裡。一般檢測的報告照常產生。

使用者在檢測頁選擇研究檢測並同意（規劃見 toomore/anoni-net-ws#559），入口網站的設定 `research_open` 打開、`research_slots` 還有名額時才接受，預設關閉。開始之前入口網站先看 `status` 的 `research`，金鑰或 age 有問題時不接受。

- 公鑰在 `/etc/vessel-inspect.env` 的 `VESSEL_INSPECT_RESEARCH_KEYS`，多把之間用空白分隔。新的是 age 的後量子公鑰（`age1pq1` 開頭），舊的是 32 bytes 原始 X25519 公鑰的 base64。全部的公鑰要是同一種，混用、沒有設定或其中一把格式不對時，不產生研究資料，也不能開始研究檢測，原因印在 stderr
- 後量子公鑰：同一份壓縮過的內容用 age 一次加密給全部的公鑰，寫成 `<封包>.pcap.age` 與 `<封包>.logs.age`。age 找不到或版本低於 1.3.0 時不寫入，也不能開始研究檢測
- 舊的 X25519 公鑰：照原本的方式（X25519、HKDF-SHA256、AES-256-GCM，`info` 是 `vessel-inspection-research`）每把各加密一份，記下公鑰 SHA-256 的前 16 個字元，寫成 `.sealed`
- 研究金鑰從 X25519 換成後量子時，每位維護者各用 `research.py keygen` 產生一把新的，全部到齊之後一次換掉 `VESSEL_INSPECT_RESEARCH_KEYS`。換之前寫入的 `.sealed` 留到期限（結束後 30 天）刪除，舊的私鑰要保留到那時候才能解開
- 研究的標記記在那次檢測的狀態檔。入口網站在檢測開始與結束時 `clear` 會刪除狀態檔，標記一起消失，通道位址重複使用時，下一台裝置不會被當成研究檢測
- `research/<ID>/meta.json` 是明文，只有城市、通道位址、結束時間與刪除時間（結束後 `RESEARCH_DAYS`，30 天），`purge` 依它刪除，不需要入口網站。內容不完整的 meta 不影響其他研究檢測與 `purge`，資料夾放滿一天後刪除
- 封包裡沒有這台裝置的那幾份不留下檔案，同一份封包重新分析時覆蓋原本的檔案。研究資料寫入失敗只印出錯誤，不影響一般檢測，封包照常刪除

入口網站經 `inspect-remote` 呼叫 `research-start`、`research-stop` 與 `research-delete`：

- `research-start` 的結束日期最遠是 8 天後（`RESEARCH_UNTIL_DAYS`），檢測本身最長 7 天。`research-delete` 刪除之後資料夾還在時以失敗結束，入口網站下次再試
- 裝置確認之後，先 `clear` 再 `research-start`，研究 ID 當下存進資料庫，之後才請節點開始複製，不會有沒標記到的封包。節點開始失敗時，下一次重試會先刪掉上一次的 ID 再重新標記
- 到期結束時，最後一份封包分析完、產生報告之後 `research-stop`，再 `clear`。資料留到期限，報告也保存 30 天
- 在預定的日期之前結束時，入口網站當下排進刪除，worker 下一次執行時 `research-delete`，報告照一般檢測保存 7 天
- 資料庫裡那次檢測被刪除時（使用者刪除報告、刪除裝置或帳號、新的檢測取代、報告到期），trigger 把研究 ID 排進 `research_deletions`，worker 呼叫 `research-delete`，失敗的下次再試

手動操作用在維護者自己的裝置測試，或入口網站沒有接上時，順序是先從入口網站開始檢測、在裝置上確認，再標記：

```bash
set -a; . /etc/vessel-inspect.env; set +a   # 公鑰與資料目錄，跟計時器執行時相同
python3 -I /opt/vessel-inspect-app/analyze.py research start --node <城市> --address <通道位址> --until <結束的日期，UTC>
python3 -I /opt/vessel-inspect-app/analyze.py research list          # 檔案數、大小，以及標記是否還在（`marked`，false 代表順序錯了或已被清除）
python3 -I /opt/vessel-inspect-app/analyze.py research stop --id <ID>    # 停止保存，已經保存的留到期限
python3 -I /opt/vessel-inspect-app/analyze.py research delete --id <ID>  # 停止並刪除
```

手動標記的研究檢測，入口網站不知道它的 ID，使用者提早結束時要手動執行 `research delete`。

維護者的鑰匙與解密用 `tools/research/research.py`，在維護者自己的電腦上執行，需要 age 1.4.0（`age` 與 `age-keygen`），解開舊的 `.sealed` 另外需要 `cryptography`：

```bash
R=~/vessel-research && mkdir -p -m 700 $R && umask 077          # repo 以外、只有自己能讀取的資料夾
python3 tools/research/research.py keygen --out - | gpg -e -r <自己的 PGP 鑰匙> > $R/research-key.gpg   # 公鑰印在 stderr
scp -r <分析主機>:/var/lib/vessel-inspect/research/<ID> $R/<ID>
gpg -d $R/research-key.gpg | python3 tools/research/research.py open --key - --in $R/<ID> --out $R/<ID>-open
```

鑰匙、解開的資料夾與報告的草稿都放在 repo 以外。這個 repo 是公開的，檔案放在工作目錄裡，一次 `git add` 就會公開。`research.py` 寫出的檔案只有自己能讀取，`keygen`、`open` 與 `seal` 的 `--out` 指到 git 的工作目錄裡時會停止。`open` 只寫進新的資料夾，或它之前解開過的資料夾。

`keygen` 呼叫 `age-keygen -pq` 產生後量子金鑰，確認公鑰是 `age1pq1` 開頭，`--out` 指定檔案時權限是 600，已經有同名的檔案就停止，不會覆寫。直接用 `age-keygen | gpg -e -r <自己的 PGP 鑰匙> > $R/research-key.gpg` 也可以，age 1.4.0 預設就是後量子金鑰，公鑰同樣印在 stderr。

`open` 依鑰匙的種類解開對應的檔案。age 的身分（`AGE-SECRET-KEY-PQ-1` 開頭）解開 `.age`，私鑰經 stdin 交給 `age --decrypt -i -`，不寫成暫存檔。舊的 X25519 私鑰解開 `.sealed`。換鑰匙前後寫入的資料夾兩種都有，各用各的鑰匙執行一次，`--out` 指定同一個資料夾，不屬於這把鑰匙的檔案計入最後一行的 `not sealed to this key`。

`open` 寫出每份封包的 pcap、Zeek 的紀錄，以及 `destinations.csv`：每個目的地（SNI、HTTP 的 Host、DNS 回答的名稱，都沒有時用 IP）的連線數、上傳與下載量、第一次與最後一次的時間、出現的小時數與連接埠。`destinations.csv` 由資料夾裡已經解開的全部封包產生，兩把鑰匙解開到同一個資料夾時包含兩者。上傳與下載量跟分析主機一樣用封包的 IP 表頭加總，不用 Zeek 的計數。改版之前解開的資料夾，用 `research.py table --dir <資料夾>` 重新產生。私鑰不放到任何一台主機，解開的內容判讀完就刪除。

同一台裝置再檢一次時，`research.py diff --before <上次的 destinations.csv> --after <這次的>` 把兩份表格依網域合併，比較每小時的連線數，寫出 `diff.csv`，研究報告的「跟上次比較」用它判讀，寫法見 `tools/research/REPORT.md`。`--out` 跟其他輸出一樣不能指到 git 的工作目錄裡。上次的表格在交付之後就刪除了，`--before` 用的是上次另存的比較摘要，見下面的「跟上次比較的摘要」。

### 間諜軟體初篩

研究報告的「已知的監控軟體」由 `research.py ioc` 比對，判讀與寫法見 `tools/research/REPORT.md` 的「間諜軟體初篩」：

```bash
python3 tools/research/research.py lists --out $R/ioc-lists
python3 tools/research/research.py ioc --dir $R/<ID>-open --lists $R/ioc-lists --ended <檢測結束的日期，UTC> --out $R/ioc.csv
```

`lists` 用 `analyze.py` 的 `update_lists` 下載分析主機每 6 小時下載的那幾份名單（間諜軟體、跟蹤軟體、惡意網站與威脅情報，不含廣告），放到 `--out` 底下的 `lists/`，送出的請求跟分析主機相同，不含使用者的任何資料。`ioc` 讀 `open` 寫出的 Zeek 紀錄，跟名單與 `tools/research/indicators.csv` 比對，不上網查詢。名單缺了任何一份就停止，不會把比對得比較少的結果當成沒有命中。`node/exclude.txt` 列的名稱一樣不比對。`--ended` 是檢測結束的日期，報告在那之後才發布的命中，`after_end` 欄寫 `yes`。`ioc.csv` 跟其他輸出一樣只有自己能讀取，不能寫進 git 的工作目錄。

`indicators.csv` 收錄 MVT 的 mvt-indicators 沒有、跟台灣的使用者有關的調查報告，欄位是 `type,indicator,family,published,source,url,note`。只收公開、查得到原文的報告，每一列寫出報告的名稱、發布日期與網址，同一個指標出現在幾份報告就寫幾列。不收的：公共 DNS 解析器、CDN 與共用主機的位址（例如 `223.5.5.5`、Cloudflare），報告註明沒有惡意活動的網域，只靠 WHOIS 或主機名稱推論出來的關聯，以及 MVT 已經收錄的調查。這些指標只用在研究檢測，由維護者確認之後才寫進報告，一般檢測的自動報告不比對。

### 對照是哪個 App

連線資料看不出是哪個 App 發出的。iPhone 的「App 隱私權報告」記錄每個 App 連過哪些網域，以及何時使用位置、麥克風、相機這類權限，可以匯出成檔案（規劃見 toomore/anoni-net-ws#581）。`research.py apps` 把它跟解開的研究資料對照：

```bash
python3 tools/research/research.py apps --dir $R/<ID>-open --report $R/<ID>-app-report.ndjson
```

檢測頁還沒有附上這份檔案的功能，同意頁與隱私權政策也沒有寫到，目前只用在維護者自己的裝置。

結果寫進解開的資料夾，`done` 時一起刪除，匯出的檔案本身用 `done --also` 刪除。沒有 `open` 標記的資料夾，要用 `--out` 指定 repo 以外的資料夾。時間都是 UTC，不上網查詢，畫面上只印出總數。

| 檔案 | 一列是什麼 | 用來回答 |
|---|---|---|
| `apps.csv` | Vessel 看到的一個目的地，名稱跟 `destinations.csv` 相同 | 這個目的地是哪個 App 連的 |
| `app-domains.csv` | App 隱私權報告的一筆網路紀錄 | 哪些連線 Vessel 沒有看到，當時有沒有資料 |
| `app-access.csv` | 一次權限的使用 | 使用的當下與之後 5 分鐘上傳了多少 |

`apps.csv` 的 `match` 是報告裡有幾個 App 連過這個網域（`one`、`several`、`none`），`apps` 依時間吻合的連線數由多到少排列。App 隱私權報告對同一個 App 與網域只記第一次、最後一次與次數，不是每條連線都有時間，所以另外用時間核對，每條連線算進下面其中一欄，三欄都沒有算到的是報告裡沒有的網域：

| 欄位 | 意思 |
|---|---|
| `one_app` | 只有一個 App 的時間範圍涵蓋這條連線 |
| `several_apps` | 有好幾個 App 的時間範圍都涵蓋 |
| `out_of_time` | 網域在報告裡，時間卻不在任何一個 App 的範圍內，前後容許 1 分鐘的誤差（`APP_SLACK`，暫定） |

`named_by_lookup` 是名稱只從 DNS 查詢推得的連線數。CDN 上的很多網站共用位址，這些連線的名稱比較不確定。

`app-domains.csv` 的 `first_was` 與 `last_was` 寫出那個小時 Vessel 有沒有資料：`data` 是有，`gap` 是檢測期間沒有資料的小時，`before` 與 `after` 是檢測期間以外。`vessel_lookups` 有次數、`vessel_connections` 是 0 的，多半是節點的過濾名單擋下的網域。

`app-access.csv` 的 `app_up_bytes` 只加總由這個 App 單獨對應到的連線，`all_up_bytes` 是同一段時間的全部上傳。連線只要有一部分落在這段時間就整條計入，時間接近不代表傳的是那次使用的內容。

檔案來自使用者的手機，內容不能直接相信。名稱、時間與次數不符合格式的紀錄不寫進表格，只印出略過幾筆。

### 連往哪些服務

研究報告的「連往的服務」由 `research.py services` 產生，它把 `destinations.csv` 的目的地依服務合併，寫法見 `tools/research/REPORT.md`：

```bash
python3 tools/research/research.py services --dir $R/<ID>-open                                             # 時間用台灣時間，其他時區加上 --tz
python3 tools/research/research.py services --dir $R/<ID>-open --report $R/<ID>-app-report.ndjson   # 有 App 隱私權報告時，加上是哪個 App
```

| 檔案 | 內容 |
|---|---|
| `services-used.csv` | 一列是一個服務：類別、比對到的網域、連線數、上傳與下載量、出現的天數與小時數、第一次與最後一次的時間、App，以及全部的目的地 |
| `services-used.json` | 報告的那個區塊（標題、說明與表格），讀過之後放進 `report.json` 的 `blocks` |

網域屬於哪個服務，記在 `tools/research/services.csv`，用最長的網域比對，`mail.google.com` 是 Gmail，其他的 `google.com` 是 Google。沒有名稱的 IP 位址合成一列，不猜是誰的，區域網路另外一列。表上沒有的網域各自一列，`category` 是 `unknown`。合計跟 `destinations.csv` 相同。寫入的位置與刪除的方式跟 `apps` 相同，不上網查詢，畫面上只印出總數，包括查得到的服務占多少流量。這個指令只在本機比對，`maintainers only, no Claude` 的檢測也可以執行。

`services.csv` 的欄位：

| 欄位 | 意思 |
|---|---|
| `service`、`category` | 服務的名稱與類別，類別的清單在 `research.py` 的 `CATEGORIES`。同一個服務只能有一種類別 |
| `shared` | `yes` 是其他 App 與網站也會連到的網域（登入、廣告、統計、雲端主機），看到連線不代表使用者用了那個服務 |
| `service_en`、`service_cn` | 名稱有中文時的英文，以及跟正體不同時的簡體，英文與簡體的報告用它顯示 |
| `company` | 公司的名稱，只填在很多 App 與網站都會內建的服務（`shared` 是 `yes`），用拉丁字母，三個語系的報告都直接顯示。一般檢測的報告用它列出收到資料的廣告、統計與追蹤公司 |
| `basis` | 依據的種類：`site` 是服務自己的網站，`page` 是官方網頁或文件裡寫出這個網域，`certificate` 是 TLS 憑證寫出營運者或服務的網域，`registry` 是頂級網域的註冊資料寫出營運者（例如 `.apple`），`third-party` 是第三方公開的資料 |
| `source`、`checked` | 依據的網址與查證的日期 |

改了 `services.csv` 之後，也要複製到分析主機的 `/opt/vessel-inspect-app/`，一般檢測才會用到新的內容。新增一筆時先找到公開的依據，找不到就不收。不轉錄其他專案的清單（例如 nDPI 是 LGPLv3，這個 repo 是 MIT）。從研究檢測看到還沒有收錄的網域時，只收一般人都能使用的公開服務，不收只有少數人會連的網域，例如個人網站、公司內部的系統。commit 與 PR 也不寫出網域是從檢測看到的，這個 repo 是公開的。補的時候依類別整批補，例如看到一家銀行就把常見的銀行一起補上，只補看到的網域，等於公開受測裝置連過哪裡。

### 判讀

研究資料只經社群的 Claude Console 組織交給 Claude 判讀，同意頁與隱私權政策寫的是「經 Anthropic 的 API，依商業條款」。Claude.ai 的 Pro、Max 訂閱適用消費者條款，所以維護者平常登入訂閱的 Claude Code 不能用來讀解開的資料。雲端的 Claude Code session 一律用訂閱的身分，同樣不能用。

判讀在維護者自己的電腦上，另外開一個 Claude Code session，設定目錄放在解開的資料夾裡，Console 組織的 API 金鑰用 PGP 加密保存在 `$R` 底下：

```bash
python3 tools/research/research.py findings --dir $R/<ID>-open --lists $R/ioc-lists/lists   # 一般檢測的檢查項目，寫進 findings.json
python3 tools/research/research.py services --dir $R/<ID>-open                                # 連往的服務，寫進 services-used.csv 與 .json
(cd $R/<ID>-open && ANTHROPIC_API_KEY=$(gpg -d $R/console-key.gpg) CLAUDE_CONFIG_DIR=$PWD/.claude-session claude)
```

- 開始讀資料之前先執行 `/status`，確認使用中的是 API 金鑰，組織是社群的 Console 組織。Claude Code 問要不要使用這把金鑰時，選擇使用
- Claude Code 預設把對話紀錄以明文保存在 `~/.claude/` 30 天，判讀的對話裡會有使用者的資料。`CLAUDE_CONFIG_DIR` 讓這個 session 的對話紀錄與設定都寫在解開的資料夾裡，`done` 時一起刪除。新的設定目錄也不會沿用平常的訂閱登入
- 照 `tools/research/REPORT.md` 寫成 `report.json`，檢查項目表以 `findings.json` 為準，「連往的服務」用 `services-used.json`
- `research list` 標出 `maintainers only, no Claude` 的檢測不開這個 session，`findings` 照樣執行（只在本機比對，不交給 Claude），其餘由維護者自己判讀

`findings` 用 `inspect/analyze.py` 的程式，把一般檢測做的檢查重新做一次：跟蹤軟體、間諜軟體、惡意網站與威脅情報的名單，繞過 Vessel 的查詢，以固定間隔連線的目的地等。名單、連線名稱的認定與分析主機相同，例如經名稱連到的加密 DNS 位址不算繞過 Vessel 的查詢。`--lists` 指到 `lists` 下載的 `lists/` 時跟 `ioc` 共用同一份名單，資料夾裡沒有或超過一天時重新下載，沒有指定時下載到暫存資料夾、用完刪除，名單的日期寫在每份結果的 `lists_at`。結果寫進解開的資料夾的 `findings.json`，`done` 時一起刪除。沒有 `open` 標記的資料夾，要用 `--out` 指定 repo 以外的檔案，`findings` 不會替它加上標記。

### 研究報告的交付

研究報告照 `tools/research/REPORT.md` 寫成 JSON，在維護者的電腦上用那次檢測的公鑰加密，入口網站只收到密文，使用者在檢測頁用自己的報告鑰匙打開（規劃見 toomore/anoni-net-ws#559）：

```bash
python3 tools/research/research.py check --in $R/report.json            # 檢測頁畫得出來
ssh <入口主機> 'cd ~/app/vessel/deploy && sudo docker compose exec -T api python -m app.admin research list'
KEY=$(ssh <入口主機> 'cd ~/app/vessel/deploy && sudo docker compose exec -T api python -m app.admin research key <ID>')
python3 tools/research/research.py seal --to "$KEY" --in $R/report.json --out $R/sealed.json
ssh <入口主機> 'cd ~/app/vessel/deploy && sudo docker compose exec -T api python -m app.admin research deliver <ID>' < $R/sealed.json
python3 tools/research/research.py done --dir $R/<ID>-open --also $R/report.json $R/sealed.json
```

`research list` 列出已經結束、資料還在保存期間的研究檢測，以及哪些已經有研究報告。標出 `maintainers only, no Claude` 的，是使用者在同意頁勾選了「不要經 Claude 判讀」：那次解開的資料、`destinations.csv`、比較摘要與報告的草稿都不交給 Claude 或其他 AI 模型，由維護者自己判讀與撰寫。`key` 印出使用者的瀏覽器產生的公鑰，公鑰本來就是公開的值。`seal` 先做 `check` 的檢查，再用跟分析主機相同的方式加密（`analyze.py` 的 `sealed_output`，種類是 `research`），後量子的公鑰需要 age 1.4.0。`deliver` 只收 `seal` 的輸出，確認跟那次檢測的鑰匙種類相符，再次執行會取代前一份。研究報告跟著那筆檢測保存與刪除，使用者的站內信箱出現「研究報告可以看了」的通知。

放上檢測頁之後執行 `done`，刪除 `open` 解開的資料夾（包含 `findings.json` 與判讀 session 的 `.claude-session`）與報告的檔案。`done` 只刪除 `open` 留下標記（`.vessel-research-opened`）的資料夾，改版之前解開的資料夾沒有標記，要手動刪除。隱私權政策寫了維護者電腦上的副本在研究報告放上檢測頁之後刪除，最晚在檢測結束後 30 天內。

### 跟上次比較的摘要

使用者同意研究檢測時可以勾選「之後想再檢一次」（`device_inspections.research_again`）。勾選的話，維護者交付研究報告的同時另存一份比較用的摘要，同一台裝置下一次研究檢測的報告用它寫「跟上次比較」：

```bash
python3 tools/research/research.py baseline make --dir $R/<ID>-open --to <每位維護者的研究公鑰> --hours <有資料的小時數> --out $R/baseline.json
ssh <入口主機> 'cd ~/app/vessel/deploy && sudo docker compose exec -T api python -m app.admin research keep <ID>' < $R/baseline.json
# 下一次研究檢測（新的 ID）判讀時
ssh <入口主機> 'cd ~/app/vessel/deploy && sudo docker compose exec -T api python -m app.admin research earlier <新的 ID>' > $R/earlier.json
gpg -d $R/research-key.gpg | python3 tools/research/research.py baseline open --key - --in $R/earlier.json --out $R/earlier-open.json
python3 tools/research/research.py diff --before $R/earlier-open.json --after $R/<新的 ID>-open/destinations.csv --after-hours <這次的小時數> --out $R/diff.csv
```

`baseline make` 從 `destinations.csv` 依網域合併，只留每個網域的連線次數、上傳與下載量，以及有資料的小時數，不含封包、時間、連接埠與子網域，用維護者的後量子公鑰加密（`analyze.py` 的 `age_seal`，種類是 `baseline`），每位維護者都能用自己的鑰匙打開。入口網站只收到密文（`research_baselines`，一台裝置一份），`keep` 只在使用者勾選了、研究檢測到期結束、研究報告還在保存時才接受，再次執行會取代前一份，保存到當天起 `policy.RESEARCH_BASELINE_DAYS`（90）天。`earlier` 印出同一台裝置上一次的摘要，`research list` 會標出哪些要另存、哪些有上次的摘要可以比較。

裝置有摘要時開始的研究檢測（`device_inspections.research_retest`）是為它保存的那一次，不占 `research_slots`，同時進行的上限 `RESEARCH_AT_ONCE` 照算，`research_open` 關閉時一樣不接受。

摘要跟著裝置保存，新的檢測取代那筆檢測時不刪除。以下情形會刪除：使用者在檢測頁刪除摘要、刪除研究檢測的報告、刪除裝置或帳號，或是保存期限到了（worker 每次執行時刪除過期的）。刪除一般檢測的報告不影響摘要。`baseline open` 解開的檔案跟其他解開的資料一樣放在 repo 以外，判讀完就刪除。

## 入口網站的呼叫

入口網站用 SSH 連到分析主機，金鑰綁定 `inspect-remote`，只能取得加密的報告與負責人的摘要、清除結果、查詢狀態，以及在檢測結束時要 `recv.py` 立刻切檔：

```
command="/opt/vessel-inspect-app/inspect-remote",restrict,from="<入口主機的 tailnet IP>" ssh-ed25519 AAAA... vessel-portal
```

## 安裝

分析主機需要 Docker、Python 3、`python3-cryptography`（舊的 X25519 公鑰）、age 1.4.0（後量子公鑰）與 Tailscale，節點需要 `tcpdump`，以及 `node/README.md` 的「裝置檢測」。

Zeek 讀取的封包內容可能被任何人操控，所以容器以 `nobody`（UID 65534）執行，不連網路、拿掉所有特權、檔案系統唯讀，記憶體與行程數有上限（`analyze.py` 的 `ZEEK_RUN`）。封包從標準輸入讀取，容器裡只掛載這一次的紀錄目錄。Zeek 寫出的紀錄只當成一般檔案讀取，連結會讓那一份封包的分析失敗。一份封包的紀錄合計超過 64 MB 時也不讀取，跟逾時一樣計一次。紀錄裡的位址要是通道子網路的位址才會累計，其他的不讀也不寫任何檔案。分析與清除的服務（`vessel-inspect-batch.service`、`vessel-inspect-purge.service`）只能寫入 `/var/lib/vessel-inspect`，系統其他部分唯讀，記憶體有上限。

映像在分析主機上從 `inspect/zeek/Dockerfile` 建置，名稱是 `localhost/vessel-zeek`。官方映像的 Debian 套件停在它建置的那一天，這一層把套件升級到當下的版本，Zeek 本身不變。每個月，或 Security 分頁列出這個映像的漏洞時重新建置一次，`--no-cache` 才會取得新的套件：

```bash
install -d /opt/vessel-inspect-app/zeek && cp inspect/zeek/Dockerfile /opt/vessel-inspect-app/zeek/
docker build --pull --no-cache -t localhost/vessel-zeek /opt/vessel-inspect-app/zeek
```

映像還沒有建置時分析會失敗，封包留到下一次，所以已經在運作的分析主機先建置映像，再換上新的 `analyze.py`。升級 Zeek 時改 Dockerfile 的 digest，在本機建置並執行 `inspect/tests`，合併之後在分析主機重新建置。

age 用官方 GitHub release 的 1.4.0，下載之後比對 SHA-256 再安裝。Debian 與 Ubuntu 的 apt 套件版本較舊，不支援後量子金鑰。下方的 SHA-256 是 release 頁面記錄的值，x86_64 的主機用 `linux-amd64`，ARM 的主機用 `linux-arm64`：

| 檔案 | SHA-256 |
|---|---|
| `age-v1.4.0-linux-amd64.tar.gz` | `63d2f666efd5456eff86c956449ecb322f2b6eb6c5a5af4714ebb318650867cd` |
| `age-v1.4.0-linux-arm64.tar.gz` | `2d6f8a8c3eb30f365103993601a71fce71e57eeccf6a4c43c42192f899eab436` |

```bash
# 分析主機：age 1.4.0（ARM 的主機把 amd64 換成 arm64，SHA-256 換成上表那一列）
curl -fsSLo /tmp/age.tar.gz https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-linux-amd64.tar.gz
echo '63d2f666efd5456eff86c956449ecb322f2b6eb6c5a5af4714ebb318650867cd  /tmp/age.tar.gz' | sha256sum -c -
tar -xzf /tmp/age.tar.gz -C /tmp age/age && install -m 755 /tmp/age/age /usr/local/bin/age && age --version   # v1.4.0

# 分析主機
install -d /opt/vessel-inspect-app; cp inspect/recv.py inspect/analyze.py inspect/inspect-remote node/exclude.txt tools/research/services.csv /opt/vessel-inspect-app/
install -d /opt/vessel-inspect-app/zeek && cp inspect/zeek/Dockerfile /opt/vessel-inspect-app/zeek/
docker build --pull --no-cache -t localhost/vessel-zeek /opt/vessel-inspect-app/zeek
printf 'VESSEL_INSPECT_LISTEN=<tailnet IP>:9400\nVESSEL_INSPECT_NODES=sg=<sg 節點的 tailnet IP> jp=<jp 節點的 tailnet IP>\nVESSEL_INSPECT_HOME=/var/lib/vessel-inspect\nVESSEL_INSPECT_EXCLUDE=/opt/vessel-inspect-app/exclude.txt\nVESSEL_INSPECT_AGE=/usr/local/bin/age\nVESSEL_INSPECT_REQUIRE_KEYS=1\n' > /etc/vessel-inspect.env
install -d -m 700 /var/lib/vessel-inspect
python3 -I /opt/vessel-inspect-app/analyze.py update-lists
cp inspect/systemd/* /etc/systemd/system/ && systemctl daemon-reload
systemctl enable --now vessel-inspect-recv.service vessel-inspect-batch.timer vessel-inspect-purge.timer vessel-inspect-lists.timer

# 節點：node.env 加上 INSPECT_SINK=<分析主機的 tailnet IP>:9400
cp node/host/vessel-inspect-stream.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now vessel-inspect-stream.service
```

`VESSEL_INSPECT_AGE` 讓計時器與 `inspect-remote` 用同一個 age，不受 SSH 與 systemd 各自的 `PATH` 影響。已經在運作的分析主機改用後量子公鑰時，照上方安裝 age，在 `/etc/vessel-inspect.env` 加上 `VESSEL_INSPECT_AGE=/usr/local/bin/age`，再把 `analyze.py` 與 `inspect-remote` 複製到 `/opt/vessel-inspect-app/`。`inspect-remote` 接受 `age1pq1` 開頭、1959 字元、只有小寫 bech32 字元的公鑰，以及原本的 X25519 公鑰。

## 名單的更新

`vessel-inspect-batch.timer` 每 5 分鐘執行一次 `analyze.py batch`，一份封包是一個節點 5 分鐘的流量，Zeek 幾秒就分析完。Zeek 限制用一個 CPU，10 分鐘（`ZEEK_SECONDS`）沒有完成就停止它的容器，封包留到下一次，接著分析後面的封包。同一份封包失敗 3 次（`CAPTURE_TRIES`）就刪除，包含逾時、Zeek 以錯誤結束、紀錄太長，以及批次在分析它的時候被終止。刪除之前，把封包裡每台裝置有流量的小時記進它的狀態檔（`missed`），報告頁寫出這些小時的資料不完整，負責人的摘要不包含。`analyze.py status` 的 `given_up` 是最近一天刪除的數量，入口網站據此告警。Docker 沒有回應或映像不存在時不計次數，每次都重試，仍沒有分析成功的放滿一天由 `purge` 刪除。整次執行超過 45 分鐘時 systemd 會結束它，下一次執行先停掉留下的 Zeek 容器、清掉 `work/`，再從等待中的封包繼續。

`vessel-inspect-purge.timer` 每小時執行一次 `analyze.py purge --days 8`，刪除到期的狀態檔、放滿一天的封包與到期的研究資料。它有自己的計時器，分析受阻或失敗時，到期的資料照樣刪除。已經在運作的分析主機更新時，複製 `inspect/systemd/` 的單元之後執行 `systemctl daemon-reload` 與 `systemctl enable --now vessel-inspect-purge.timer`。

`vessel-inspect-lists.timer` 每 6 小時執行一次 `analyze.py update-lists`（UTC 05:40、11:40、17:40、23:40，各延後最多 10 分鐘），主機當時關機的話開機後補做。四份名單之外也下載跟蹤軟體的 App 名稱表（`lists/stalkerware-apps.csv`），加密 DNS 伺服器的名稱與位址（`lists/doh.txt`、`lists/doh-ips.txt`），動態 DNS 與常被濫用的代管服務（`lists/dyndns.txt`、`lists/hoster.txt`），以及間諜軟體的指標（`lists/spyware.csv`）。某一份下載失敗時保留上一份，其他照常更新，指令以失敗結束，`systemctl status vessel-inspect-lists.service` 看得到是哪一份。沒有 App 名稱表時照常分析，只是報告不寫 App 名稱。沒有加密 DNS 伺服器的名單時，只算 53 與 853 埠。沒有間諜軟體的指標時，那一項不比對。

封包只跟分析當下的名單比對，分析完就刪除，名單停止更新的那段時間事後無法補比對。所以名單的時間有兩處看得到：

- `status` 回報最舊一份名單的下載時間（`lists_at`，有名單還沒下載時是 `null`）。有裝置在檢測時，worker 把它記下來，`deploy/health_warn.py` 在超過 24 小時沒有更新時推播
- 報告帶著產生當下的 `lists_at`，報告頁寫出名單更新的時間，超過一天時提醒這段期間新增的網站沒有比對到
