<a id="zh-tw"></a>

# vessel

**正體中文** | [English](#en)

Vessel 是[匿名網路社群 anoni.net](https://anoni.net/) 架設的 VPN。連線使用 AmneziaWG 並加上混淆，在會阻擋 VPN 的網路上比較不容易被辨識。帳號不需要 email，用一組隨機的帳號號碼登入，裝置的金鑰在瀏覽器裡產生，私鑰不會送到社群的伺服器。

目前以邀請碼分批開放，網址是 <https://vessel.anoni.net/>。

## Vessel 能做到與做不到的事

- 你所在網路的業者只能看到你連到 Vessel 的節點，無法看到你接著連去哪裡
- 社群的節點可以看到你連往哪些網域，Vessel 不提供匿名。需要匿名時，請使用 [Tor Browser](https://www.torproject.org/)
- 節點不記錄連線的目的地與時間，DNS 解析器也不記錄查詢。選了網域過濾的裝置，查詢會轉給 Quad9 或 Cloudflare 判斷，它們看得到查詢的網域與節點的 IP，看不到你的 IP
- 你在某台裝置上開啟裝置檢測時是例外，檢測期間（最長 7 天）那台裝置的連線會複製到社群的分析主機，留下與不留下的內容列在 [`inspect/README.md`](inspect/README.md)

## 目錄

| 目錄 | 內容 |
|---|---|
| `node/` | 節點：AmneziaWG 3.1 加上兩個 unbound 解析器，一個不過濾，一個提供「擋惡意網站」與「再擋廣告」兩種過濾，以及管理使用者的 `awgctl` |
| `api/` | 入口網站的後端（FastAPI、PostgreSQL） |
| `web/` | 入口網站的前端（Vite、Preact） |
| `deploy/` | 後端的 compose 與 nginx 設定範例 |
| `relay/` | 其他團體營運的入口：轉送 UDP 到節點的腳本與營運規範 |
| `inspect/` | 裝置檢測的分析端：接收節點送來的封包、自動分析，並產生檢測結果 |
| `tools/` | 維護用的工具：檢查連線在 DPI 工具眼中的樣子、檢查連線請求、產生主機上映像的 SBOM，以及研究檢測的報告 |

回報問題與參與開發見 [CONTRIBUTING.md](CONTRIBUTING.md)，開發的方式與規則見 [AGENTS.md](AGENTS.md)。安全性問題請照 [SECURITY.md](SECURITY.md) 私下通報。

節點的 IP、伺服器金鑰與使用者的設定檔都不在 repo 裡。

## 授權

程式碼以 [MIT](LICENSE) 授權釋出。建立裝置時城市旁的國旗來自 [flag-icons](https://github.com/lipis/flag-icons)（MIT 授權，Copyright (c) 2013 Panayiotis Lipiridis）。

<a id="en"></a>

# vessel

[正體中文](#zh-tw) | **English**

Vessel is a VPN run by the [anoni.net community](https://anoni.net/). It uses AmneziaWG with obfuscation, which makes it harder to recognize on networks that block VPNs. Accounts need no email: you sign in with a random account number, and device keys are generated in your browser, so private keys never reach the community's servers.

Vessel is at <https://vessel.anoni.net/>. Invite codes go out in rounds for now.

## What Vessel does and does not do

- Your network provider sees only that you connect to a Vessel node, not where you go from there
- The community's nodes can see which domains you connect to, so Vessel does not make you anonymous. Use [Tor Browser](https://www.torproject.org/) when you need anonymity
- Nodes keep no record of where or when you connect, and the DNS resolvers log no queries. On devices with a DNS filter, lookups go to Quad9 or Cloudflare for a verdict. They see the domain and the node's IP address, not yours
- The exception is a device on which you turn on a device inspection. During the inspection, for at most 7 days, that device's connections are copied to the community's analysis host. What is and is not kept is listed in [`inspect/README.md`](inspect/README.md) (in Chinese)

## Layout

| Directory | Contents |
|---|---|
| `node/` | The node: AmneziaWG 3.1 with two unbound resolvers, one unfiltered and one serving both filters (malware, malware and ads), and `awgctl` for managing peers |
| `api/` | Portal backend (FastAPI, PostgreSQL) |
| `web/` | Portal frontend (Vite, Preact) |
| `deploy/` | Compose file and nginx example for the backend |
| `relay/` | Entries run by other groups: a script that forwards UDP to a node, and the rules for running one (in Chinese) |
| `inspect/` | The analysis side of device inspections: receives packets from the nodes, analyses them automatically and produces the results |
| `tools/` | Maintenance tools: how connections look to DPI tools, handshake checks, SBOMs of the images running on the hosts, and reports for research inspections |

See [CONTRIBUTING.md](CONTRIBUTING.md) to report a problem or send a change, and [AGENTS.md](AGENTS.md) (in Chinese) for how to develop. Report security issues privately as described in [SECURITY.md](SECURITY.md).

Node IPs, server keys and client configs are not in this repository.

## License

The code is released under the [MIT](LICENSE) license. The country flags next to the cities when you create a device come from [flag-icons](https://github.com/lipis/flag-icons) (MIT license, Copyright (c) 2013 Panayiotis Lipiridis).
