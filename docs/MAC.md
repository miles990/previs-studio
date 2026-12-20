# 在 Mac 打開工作室

雙擊 **Previs Studio.app**。第一次開啟可能要等數秒。瀏覽器會自動開啟本機工作室，不需要登入 Mac mini 入口。預設作品資料夾是 `~/Movies/Previs Studio`。要改用其他位置，請用下方的命令列入口。

- 關掉瀏覽器分頁後，按 Dock 裡的工作室圖示可以再開。也可以在工作室選單按 ⌘O。
- 切回工作室按 ⌘F 顯示作品資料夾。給其他人影片時只交付想分享的輸出，先檢查是否包含私密音軌或素材。
- 等匯出完成，切回工作室按 ⌘Q。只關閉分頁會讓工作室繼續執行。下次啟動可能使用不同網址，請從圖示進入。
- 看到「Mac mini 入口」表示瀏覽器開到其他服務。請從 Dock 重新開啟工作室。不要把舊的 8765 書籤當成這個程式的固定網址。

## 啟動原理

原生 AppKit 程式透過系統預設瀏覽器顯示創作頁面。Finder 重開同一個執行中的 App 時，AppKit 使用既有的頁面網址。每個手動啟動的命令列程序則各自保留一個獨立的 Socket，請避免多個程序同時寫入同一個作品。

啟動程序以隔離模式執行內附 Python，從資源目錄優先尋找 FFmpeg 和 ffprobe。它先在 127.0.0.1 綁定埠 0，讓核心選出可用埠，再把同一個 Socket 交給 Uvicorn，避免檢查與綁定之間的競爭。伺服器就緒後才把網址傳給 AppKit。服務拒絕異常的 Host 和跨來源 Origin，不提供帳號隔離。只在可信任的本機帳戶使用。主程序結束時，子程序收到終止訊號，另有父程序存活檢查處理非預期退出。沒有安裝開機啟動項目。

Mac mini 的選用模型整合會檢查可執行的 `~/.local/bin/llm` 和設定檔中的本機端點。如果已指定 PREVIS_LOCAL_CLI 就保留既有選擇。CLI 路徑存在只表示已找到連接工具，無法保證模型已載入。請參閱 [Director](DIRECTOR.md) 的選用模型說明。

## 開發與重建

在 Apple Silicon 的 macOS 上用 uv 管理的可攜 Python、Xcode Command Line Tools、Homebrew FFmpeg 與含 Pillow 的專案虛擬環境執行。使用者收到本機建好的 App 後，基本的影片渲染不需要自行安裝這些工具。

```sh
uv venv --python 3.12 --managed-python
uv pip install -e '.[dev]'
.venv/bin/python tools/build_mac.py
codesign --verify "dist/Previs Studio.app"
open "dist/Previs Studio.app"
```

先結束舊的 App 再重建。建置腳本透過 uv 從目前原始碼安裝套件，複製可攜 Python 和 FFmpeg 依賴，重寫所複製的動態連結並套用本機臨時簽章。依賴尚未快取時，建置需要網路。舊版成品移至 dist 下的 prior-* 資料夾。可單獨執行命令列工作室並抑制瀏覽器自動開啟。

```sh
.venv/bin/previs-home --root "$HOME/Movies/Previs Studio" --no-browser
```

啟動錯誤請查看 `~/Library/Logs/Previs Studio.log`。每次啟動會重建紀錄。先確認影片資料夾可寫入，再確認 App 有完整資源和相符的處理器架構。請勿關閉系統安全機制。

本機建置用途為個人使用。未做 Developer ID 簽章或 Apple 公證。FFmpeg 功能與授權取決於建置來源，這台 Mac 的版本啟用了 GPL、version3 和 x264。App 帶有從 Homebrew 套件收集的授權檔及 Python 套件的中繼資料。對外散布前須另行審查所有依賴、授權、原始碼提供義務、平台相容性和簽署流程。Git 只保留建置工具。
