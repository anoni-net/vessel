# tailnet-guard

入口主機、節點與分析主機都在同一個 tailnet。Tailscale 在 iptables 的 `INPUT` 最前面放了自己的規則，tailnet 進來的連線在 ufw 之前就被放行，所以 ufw 對 `tailscale0` 的規則沒有作用。少了限制的話，任何一個節點都連得到入口主機聽在 tailnet 位址上的每一個埠。

`vessel-tailnet-guard.sh` 只擋設定檔列出的 Vessel 主機主動連進來的新連線，保留它們用得到的埠。三種主機用同一支腳本，差別在設定檔：

| 裝在哪裡 | 來源 | 連得到的埠 |
|---|---|---|
| 入口主機 | 節點 | 53（主機是 tailnet 的 DNS 解析器時）、5300（網域過濾的名單，`deploy/rpz`） |
| 入口主機 | 分析主機 | 53 |
| 節點 | 其他節點、分析主機 | 沒有 |
| 分析主機 | 節點 | 9400（接收檢測封包的埠，`inspect/README.md`） |

主機主動連出去的連線不受影響，例如入口主機的 worker 與部署用的 SSH、監控。入口主機與維護者的裝置不列在節點與分析主機的設定檔裡，管理用的連線不會被擋。規則放在 mangle 的 `PREROUTING`，在 Docker 的 DNAT 之前，主機自己的埠與容器發布的埠都涵蓋，Tailscale 與 ufw 重新載入時不會動到。IPv4 與 IPv6 的 tailnet 位址都要列。

有 Tailscale 的 ACL 時，在 ACL 設定同樣的限制更直接，這支腳本是主機上的第二層。

## 安裝

```bash
sudo install -m 755 vessel-tailnet-guard.sh /usr/local/sbin/vessel-tailnet-guard
sudo install -d -m 700 /etc/vessel
sudo install -m 600 tailnet-guard.conf.example /etc/vessel/tailnet-guard.conf   # 照範例裡這台主機的那一段填
sudo install -m 644 vessel-tailnet-guard.service /etc/systemd/system/
sudo systemctl daemon-reload
```

第一次啟用時先排一個會自動撤除的保險，確認之後再設成開機啟動：

```bash
sudo systemd-run --on-active=12min --unit vessel-guard-revert /usr/local/sbin/vessel-tailnet-guard stop
sudo vessel-tailnet-guard start
# 從被限制的主機確認：表格裡的埠連得上，其他埠連不上。在入口主機上：/internal/health 的 worker_age 持續更新
sudo systemctl stop vessel-guard-revert.timer
sudo systemctl enable --now vessel-tailnet-guard
```

位址只放在主機的 `/etc/vessel/tailnet-guard.conf`，不進 repo。新增節點或城市換主機時，把新主機的位址加進每一台的設定檔，再執行 `sudo systemctl restart vessel-tailnet-guard`。`vessel-tailnet-guard status` 印出規則與各自擋下的封包數。

## 測試

```bash
sudo bash deploy/tailnet-guard/test/netns-test.sh
```

用兩個網路命名空間模擬一台主機與它的 tailnet 對端，依序套用入口主機、分析主機與節點的設定，確認各個來源連得到哪些埠，主機主動連出去的連線不受影響，重複啟動不會多出規則，停止之後規則全部移除。
