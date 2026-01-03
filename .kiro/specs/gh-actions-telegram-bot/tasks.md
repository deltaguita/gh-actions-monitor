# 實作計劃：GitHub Actions Telegram 監控機器人

## 概述

本實作計劃將設計文件轉換為可執行的編碼任務。每個任務都建立在前一個任務的基礎上，確保增量進展和早期驗證。

## 任務

- [x] 1. 設置專案結構和依賴
  - 創建專案目錄結構
  - 創建 requirements.txt（python-telegram-bot、python-dotenv、hypothesis、pytest）
  - 創建 config.yaml.example 環境變數模板
  - 設置 pytest 和 hypothesis 測試框架
  - _Requirements: 10.2_

- [x] 2. 實作配置載入模組
  - [x] 2.1 實作 Config dataclass 和 ConfigLoader 類別
    - 從環境變數和 .env 檔案載入配置
    - 實作 validate_repos() 方法解析儲存庫列表
    - 實作缺失配置的錯誤處理
    - _Requirements: 1.1-1.8, 2.1-2.4_

  - [x] 2.2 編寫配置載入屬性測試
    - **Property 1: 配置載入一致性**
    - **Property 2: 缺失配置錯誤處理**
    - **Property 3: 儲存庫數量限制**
    - **Validates: Requirements 1.1-1.8**

  - [x] 2.3 編寫儲存庫解析屬性測試
    - **Property 4: 儲存庫解析往返**
    - **Property 5: 無效儲存庫過濾**
    - **Validates: Requirements 2.1-2.3**

- [x] 3. 檢查點 - 確保所有測試通過
  - 確保所有測試通過，如有問題請詢問使用者。

- [x] 4. 實作指數退避模組
  - [x] 4.1 實作 ExponentialBackoff 類別
    - 實作 next_delay() 方法
    - 實作 reset() 方法
    - 配置 initial=1.0, maximum=60.0, multiplier=2.0
    - _Requirements: 6.1, 6.2_

  - [x] 4.2 編寫指數退避屬性測試
    - **Property 12: 指數退避計算**
    - **Validates: Requirements 6.1, 6.2**

- [x] 5. 實作訊息格式化模組
  - [x] 5.1 實作 MessageFormatter 類別
    - 實作 format_run_started() 方法
    - 實作 format_run_status() 方法
    - 實作 format_run_completed() 方法
    - 使用 HTML 格式化
    - _Requirements: 4.1, 4.5, 4.6, 4.7_

  - [x] 5.2 編寫訊息格式化屬性測試
    - **Property 9: 訊息格式化完整性**
    - **Property 10: 完成狀態 Emoji 正確性**
    - **Validates: Requirements 4.1, 4.5, 4.6, 4.7**

- [x] 6. 實作 GitHub CLI 客戶端
  - [x] 6.1 實作 GitHubClient 類別
    - 實作 list_in_progress_runs() 方法
    - 實作 get_run_status() 方法
    - 實作 _execute_gh_command() 方法
    - 整合指數退避錯誤處理
    - 實作使用者觸發過濾邏輯
    - _Requirements: 3.2, 3.3, 6.1_

  - [x] 6.2 編寫使用者過濾屬性測試
    - **Property 6: 使用者觸發過濾**
    - **Validates: Requirements 3.3**

- [x] 7. 檢查點 - 確保所有測試通過
  - 確保所有測試通過，如有問題請詢問使用者。

- [x] 8. 實作 Telegram 通知模組
  - [x] 8.1 實作 TelegramNotifier 類別
    - 實作 send_run_started() 方法
    - 實作 update_run_status() 方法
    - 實作 send_run_completed() 方法
    - 整合 MessageFormatter
    - 整合指數退避錯誤處理
    - _Requirements: 4.1-4.7_

- [x] 9. 實作執行監控模組
  - [x] 9.1 實作 ActiveRun dataclass 和 RunMonitor 類別
    - 實作 active_runs 字典管理
    - 實作 start_monitoring() 方法
    - 實作 _monitor_run() asyncio 任務
    - 實作 stop_all() 優雅關閉方法
    - 實作最大執行限制（20）
    - _Requirements: 3.5, 3.6, 5.1-5.5_

  - [x] 9.2 編寫執行監控屬性測試
    - **Property 7: 活躍執行儲存完整性**
    - **Property 8: 最大執行限制**
    - **Property 11: 執行完成清理**
    - **Validates: Requirements 3.5, 3.6, 5.4**

- [x] 10. 實作發現循環模組
  - [x] 10.1 實作 DiscoveryLoop 類別
    - 實作 start() 方法
    - 實作 stop() 方法
    - 實作 _discovery_cycle() 方法
    - 整合 GitHubClient 和 RunMonitor
    - 配置 10 秒輪詢間隔
    - _Requirements: 3.1, 3.4_

- [x] 11. 實作主應用程式
  - [x] 11.1 實作 GHActionsBot 主類別
    - 整合所有元件
    - 實作 run() 方法
    - 實作 shutdown() 方法
    - 實作信號處理（SIGTERM、SIGINT）
    - _Requirements: 6.4, 6.5_

  - [x] 11.2 實作 main.py 入口點
    - 實作命令列參數解析（--test 模式）
    - 實作日誌配置
    - 實作主函數
    - _Requirements: 8.1-8.5_

- [x] 12. 檢查點 - 確保所有測試通過
  - 確保所有測試通過，如有問題請詢問使用者。

- [x] 13. 實作測試模式和模擬
  - [x] 13.1 實作 MockGitHubClient 類別
    - 實作模擬 gh CLI 回應
    - 支援 --test 命令列參數
    - _Requirements: 8.5_

- [x] 14. 創建部署腳本
  - [x] 14.1 創建 setup.sh 安裝腳本
    - 安裝 gh CLI
    - 安裝 Python 依賴
    - 創建日誌目錄
    - 測試 gh 認證
    - _Requirements: 10.1-10.4_

  - [x] 14.2 創建 gh-bot.service systemd 服務檔案
    - 配置 User=pi
    - 配置 Restart=always
    - 配置日誌輸出
    - _Requirements: 10.5, 10.6_

- [x] 15. 最終檢查點 - 完整測試
  - 運行所有單元測試和屬性測試
  - 使用 --test 模式驗證模擬功能
  - 確保所有測試通過，如有問題請詢問使用者。

## 備註

- 每個任務都引用特定需求以確保可追溯性
- 檢查點確保增量驗證
- 屬性測試驗證通用正確性屬性
- 單元測試驗證特定範例和邊界情況
