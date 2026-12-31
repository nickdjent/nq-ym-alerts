# Project Memory — NQ/YM Alerts

## 專案目標

以 GitHub Actions 排程執行 NQ/YM 期貨資料檢查，透過 Telegram 發送每日區間、60m EMA 交叉與逢回進場訊號。

## 架構與限制

- `modules/daily_range.py`：Module A 在計算 ADR 前驗證 NQ、YM 開盤棒均為本次美東 18:00，避免共用函式回退至休市前報價。FORCE_RUN 也須驗證。記錄預期與實際時間，僅發送成功後更新 last_push_date。
- `modules/ema_cross_60m.py`：Module B 60m EMA5/10 交叉；state、stale 判斷與 dedup 使用交叉 K 棒原始索引時間。
- `modules/exhaustion_signal.py`：Module C 以 60m 主趨勢與 5m 反向交叉產生每趨勢一次的進場訊號。
- `modules/telegram_formatters.py`：純函式訊息組裝，沒有資料抓取、目前時間或 Telegram 副作用，可離線測試。
- 保留交易策略、交叉判定、交易 state schema、進場去重與排程。
- Module C 先確認視窗與進場旗標，再按需查 5m（5d 空回應時可改查 1mo，拒絕過期資料）。行情失敗按商品隔離，另以 state/module_c_data_alert.json 記錄兩商品共用的一小時提醒間隔。Actions 即使失敗也需提交已完成的狀態。

## 目前訊息格式

- Module B 保留粗體標題、圖示、收 K 時間與收盤價；黃金交叉為 `🔺`，死亡交叉為 `🔻`。
- 60m 的資料索引為開 K 時間，顯示的收 K 時間定義為 `last_cross_ts + 60 分鐘`；只改顯示，所有既有狀態與比較仍使用 `last_cross_ts`。
- Module C 保留粗體 `⭐️` 標題、僅含上升/下降的 60m 主趨勢，並保留原始 5m 回檔訊號時間（不額外加 5 分鐘）。
- Module B 的 NQ 價格顯示兩位小數，YM 顯示整數。

## 目前狀態與下一步

- 已新增離線的 Telegram formatter 精確輸出測試，避免測試依賴 Yahoo Finance、目前時間或 Telegram。
- 後續若要改文案，優先修改 formatter 並同步調整其精確輸出測試；不要把顯示時間變更延伸到 state 或交易訊號判定。
