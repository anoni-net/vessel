# rpz

節點六份封鎖名單的主伺服器，架設在維護者的主機上（NSD）。節點不下載也不轉換名單，unbound 透過 Tailscale 只取得變動的部分，更新時解析器暫停約 1.5 秒，整份重新載入要 12 秒。unbound 不能提供區域傳送，所以主伺服器用 NSD。

這台主機離線時，節點繼續用手上的名單，解析不受影響，只是名單不會更新。

| 檔案 | 內容 |
|---|---|
| `Dockerfile` | NSD 的映像 |
| `nsd.conf.example` | 設定檔範本，複製成 `nsd.conf` 後填入 Tailscale 位址，每個節點一行 `provide-xfr` |
| `build-zones.sh` | 下載六份名單、清理、去重複、產生區域檔、讓 NSD 重新讀取有變動的名單 |
| `lists.sh` | 每份名單的來源、清理方式與筆數上下限 |
| `dedupe.py` | 後面的名單拿掉前面已經擋下的條目。順序要跟 `node/unbound/rpz-zones.conf.example` 相同 |

`build-zones.sh` 另外下載 Public Suffix List，全部的名稱存成 `suffixes.txt`，私有區段存成 `platforms.txt`。DNSBunker CTI 只保留託管平台底下的名稱，不收名稱本身是公開後綴的條目。`lists.sh` 的 `CTI_MAX_NAMES` 設成一個數字時，名單在這個數量以內就使用整份，預設的 0 是不使用。下載失敗或內容太短時沿用上一份。

NSD 只處理名單，看不到使用者的查詢。節點連線的 IP 不進 repo，只放在主機的 `nsd.conf` 與節點的 `node.env`。

## 安裝

```bash
sudo mkdir -p /srv/vessel-rpz/zones/state && sudo chown -R ubuntu:ubuntu /srv/vessel-rpz
# 複製 Dockerfile、build-zones.sh、lists.sh、dedupe.py、nsd.conf，以及 node/exclude.txt
cd /srv/vessel-rpz && docker build --no-cache -t vessel-rpz-nsd:alpine3.25 . && ./build-zones.sh
docker run -d --name vessel-rpz-nsd --restart unless-stopped --network host --user 1000:1000 --cap-drop ALL \
  --security-opt no-new-privileges --read-only --tmpfs /tmp:uid=1000,gid=1000 --memory 2g --pids-limit 32 \
  --log-opt max-size=5m --log-opt max-file=2 -v /srv/vessel-rpz/zones:/z \
  -v /srv/vessel-rpz/nsd.conf:/etc/nsd/nsd.conf:ro vessel-rpz-nsd:alpine3.25 nsd -d -c /etc/nsd/nsd.conf
```

映像在建置時執行 `apk upgrade`，取得 Alpine 補的安全修正。建置一定要加 `--no-cache`，否則會沿用第一次建置的套件。要更新時，在 `/srv/vessel-rpz` 用同樣的指令重新建置，`docker rm -f vessel-rpz-nsd` 之後再執行上面的 `docker run`。映像的標籤跟著 `Dockerfile` 的 Alpine 版本，Dependabot 升級 Alpine 之後，建置與執行時都換成新的標籤。重建期間節點繼續用手上的名單，只是暫時無法取得更新。

`nsd` 只聽 tailnet 的位址。ufw 管不到 tailnet 進來的連線（Tailscale 自己的規則在 ufw 之前就放行），節點能連到這台主機的哪些埠由 `deploy/tailnet-guard` 限制，見那裡的 README。節點在 UTC 04:37、10:37、16:37、22:37 取得更新，cron 在 7 分鐘前產生名單（下面的時間是台灣時間）：

```cron
30 0,6,12,18 * * * VESSEL_NTFY=http://<ntfy 主機>/<topic> /srv/vessel-rpz/build-zones.sh >> /srv/vessel-rpz/build.log 2>&1
```

設定 `VESSEL_NTFY` 之後，下載失敗、筆數超出上下限、去重複異常或 NSD 無法重新讀取時推播到 ntfy，只在狀態改變時推一次，恢復時再推一次。

新增節點時，`nsd.conf` 加一行 `provide-xfr`，再執行 `docker exec vessel-rpz-nsd nsd-control -c /etc/nsd/nsd.conf reconfig`。

改了 `build-zones.sh`、`lists.sh`、`dedupe.py` 或 `node/exclude.txt` 之後，要同步複製到主機，下一次產生名單才會生效。
