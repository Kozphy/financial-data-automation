# ITGC 變更管理抽測底稿 • 2026-12-31
範圍限單筆變更。以 GitHub PR metadata、diff、review 與 Actions 為證，不推論全期間有效性。
樣本 https://github.com/Kozphy/financial-analysis-tool/pull/2
合併日期 2026-11-29 UTC，merge SHA 0f7174da51605877e674403428dd93a5289c931d
|控制目標|程序與結果|判斷|
|---|---|---|
|異動可追溯|核對已合併 PR、FCFF 與三表程式及相應測試檔|符合追溯要求|
|測試有效|檢視 FCFF 營運資金方向及 DCF 獨立公式斷言。查詢 merge SHA 未回傳 workflow run|設計可見，執行未證實|
|權限與職責分離|需取得當時 branch protection、可寫成員及非作者批准時間|待補證|
|例外處理|由維護者補附合併前 head SHA 測試及批准紀錄，覆核人比對時間和版本後簽結|未結案|
對照 https://github.com/Kozphy/financial-data-automation/pull/7
153d683e4f8f9284d35284a0299011b196e90dae 的 Actions 52772496139 成功，查詢時 reviews 為空。不得用此結果替代上列樣本。
