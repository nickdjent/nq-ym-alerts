# Changelog

## 2026-12-30

### Fixed

- Module C 略過無需判斷進場的 5m 下載，加入備援查詢區間與最新已收盤 K 棒檢查，避免空回應中斷另一商品。
- 合併行情警告，每小時最多提醒一次。失敗時保留 Actions 失敗狀態並嘗試提交去重紀錄與成功商品狀態。
- 9 項離線測試通過。即時唯讀試跑確認 NQ、YM 視窗過期時不查 5m。

## 2026-12-25

- 修正 Module A 休市時誤用舊 K 棒的問題。兩個商品都須精確符合本次美東 18:00，強制執行也須驗證。記錄時間供查核，未通過時保留重試。
- 新增離線測試涵蓋假日、缺棒、時間偏差、夏冬令、重試、去重與發送失敗。

## 2026-08-14

### Changed

- 將 Module B 與 Module C 的 Telegram 文字組裝抽至純函式 formatter。
- Module B 移除發送時間與 EMA 行，並改為顯示真正的 60m 收 K 時間（交叉索引加 60 分鐘）；死亡交叉圖示改為 `🔻`。
- Module C 移除發送時間與主趨勢 `since`，只顯示上升/下降及原始 5m 回檔訊號時間。
- 保留既有 NQ 兩位小數、YM 整數的收盤價格式。

### Verified

- `python3 -m unittest tests.test_telegram_formatters`：4 個離線精確輸出測試通過。
- `python3 -m compileall -q modules tests`：語法檢查通過。
- `git diff --check`：未發現空白格式錯誤。
