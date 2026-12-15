# tailnet-guard

入口主機、節點與分析主機都在同一個 tailnet。Tailscale 在 iptables 的 `INPUT` 最前面放了自己的規則，tailnet 進來的連線在 ufw 之前就被放行，所以 ufw 對 `tailscale0` 的規則沒有作用。少了限制的話，任何一個節點都連得到入口主機聽在 tailnet 位址上的每一個埠。

`vessel-tailnet-guard.sh` 在入口主機上只擋節點與分析主機主動連進來的新連線，保留它們用得到的：

| 來源 | 連得到的埠 |
|---|---|
| 節點 | 53（主機是 tailnet 的 DNS 解析器時）、5300（網域過濾的名單，`deploy/rpz`） |
| 分析主機 | 53 |

入口主機主動連出去的連線（worker 與部署用的 SSH、監控）不受影響，其他 tailnet 裝置也不受影響。規則放在 mangle 的 `PREROUTING`，在 Docker 的 DNAT 之前，主機自己的埠與容器發布的埠都涵蓋，Tailscale 與 ufw 重新載入時不會動到。IPv4 與 IPv6 的 tailnet 位址都要列。

這裡只限制連進入口主機的方向。節點之間、分析主機連節點的限制要在 Tailscale 的 ACL 設定。

## 安裝

```bash
sudo install -m 755 vessel-tailnet-guard.sh /usr/local/sbin/vessel-tailnet-guard
sudo install -m 600 tailnet-guard.conf.example /etc/vessel/tailnet-guard.conf   # 填入各主機 `tailscale ip` 印出的位址
sudo install -m 644 vessel-tailnet-guard.service /etc/systemd/system/
sudo systemctl daemon-reload
```

第一次啟用時先排一個會自動撤除的保險，確認之後再設成開機啟動：

```bash
sudo systemd-run --on-active=12min --unit vessel-guard-revert /usr/local/sbin/vessel-tailnet-guard stop
sudo vessel-tailnet-guard start
# 在節點上：5300 與 53 連得上，其他埠連不上。在入口主機上：/internal/health 的 worker_age 持續更新
sudo systemctl stop vessel-guard-revert.timer
sudo systemctl enable --now vessel-tailnet-guard
```

位址只放在主機的 `/etc/vessel/tailnet-guard.conf`，不進 repo。新增節點或城市換主機時，把新主機的位址加進去，再執行 `sudo systemctl restart vessel-tailnet-guard`。`vessel-tailnet-guard status` 印出規則與各自擋下的封包數。

## 測試

```bash
sudo bash deploy/tailnet-guard/test/netns-test.sh
```

用兩個網路命名空間模擬入口主機與它的 tailnet 對端，確認節點、分析主機與其他裝置各自連得到哪些埠，入口主機仍然連得到節點，重複啟動不會多出規則，停止之後規則全部移除。
