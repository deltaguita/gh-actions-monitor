# 設計文件

## 概述

本設計描述一個 Python asyncio 應用程式，使用 python-telegram-bot v20+ 和 gh CLI 監控 GitHub Actions 工作流程。架構遵循事件驅動模式，具有兩個主要輪詢循環：發現循環（10 秒）和個別執行監控任務（5 秒）。

### 設計原則

1. **純出站連接**：無需暴露端口，所有通訊都是出站的
2. **僅記憶體狀態**：無資料庫，重啟後狀態丟失但會重新發現進行中的執行
3. **資源效率**：針對 Raspberry Pi 優化，<50MB RAM
4. **彈性**：指數退避、優雅關閉、全面日誌記錄

## 架構

```mermaid
graph TB
    subgraph "主應用程式"
        A[main.py] --> B[ConfigLoader]
        A --> C[DiscoveryLoop]
        A --> D[RunMonitor]
        A --> E[TelegramNotifier]
    end
    
    subgraph "外部服務"
        F[GitHub API via gh CLI]
        G[Telegram Bot API]
    end
    
    C -->|每 10 秒| F
    D -->|每 5 秒/執行| F
    E --> G
    
    subgraph "狀態管理"
        H[active_runs: Dict]
        I[monitoring_tasks: Dict]
    end
    
    C --> H
    D --> H
    D --> I
```

### 資料流

```mermaid
sequenceDiagram
    participant DL as 發現循環
    participant AR as active_runs
    participant RM as 執行監控
    participant TG as Telegram
    participant GH as GitHub CLI
    
    loop 每 10 秒
        DL->>GH: gh run list --status in_progress
        GH-->>DL: 執行列表
        DL->>DL: 過濾 triggeringActor
        alt 新執行發現
            DL->>TG: 發送通知
            TG-->>DL: message_id
            DL->>AR: 儲存 {run_id: {msg_id, repo, ...}}
            DL->>RM: 創建監控任務
        end
    end
    
    loop 每 5 秒/執行
        RM->>GH: gh run view {run_id}
        GH-->>RM: 狀態詳情
        alt 狀態改變
            RM->>TG: 編輯訊息
        end
        alt 執行完成
            RM->>TG: 最終更新 + emoji
            RM->>AR: 移除執行
            RM->>RM: 取消任務
        end
    end
```

## 元件和介面

### 1. ConfigLoader 類別

負責從環境變數和 .env 檔案載入配置。

```python
@dataclass
class Config:
    bot_token: str
    chat_id: str
    github_token: str
    github_username: str
    repos: List[str]
    log_file: str = "/var/log/gh-bot.log"
    discovery_interval: int = 10  # 秒
    monitor_interval: int = 5     # 秒
    max_active_runs: int = 20

class ConfigLoader:
    @staticmethod
    def load() -> Config:
        """從環境變數和 .env 檔案載入配置"""
        pass
    
    @staticmethod
    def validate_repos(repos_str: str) -> List[str]:
        """解析和驗證儲存庫列表"""
        pass
```

### 2. GitHubClient 類別

封裝所有 gh CLI 互動，包含錯誤處理和退避邏輯。

```python
class GitHubClient:
    def __init__(self, github_token: str, github_username: str):
        self.github_token = github_token
        self.github_username = github_username
        self.backoff_time = 1.0
        self.max_backoff = 60.0
    
    async def list_in_progress_runs(self, repo: str) -> List[Dict]:
        """列出指定儲存庫中由使用者觸發的進行中執行"""
        pass
    
    async def get_run_status(self, repo: str, run_id: int) -> Dict:
        """獲取特定執行的詳細狀態"""
        pass
    
    async def _execute_gh_command(self, args: List[str]) -> Dict:
        """執行 gh 命令並處理錯誤和退避"""
        pass
```

### 3. TelegramNotifier 類別

處理所有 Telegram 訊息操作。

```python
class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot = telegram.Bot(token=bot_token)
        self.chat_id = chat_id
    
    async def send_run_started(self, run_info: Dict) -> int:
        """發送新執行通知，返回 message_id"""
        pass
    
    async def update_run_status(self, message_id: int, run_info: Dict) -> None:
        """編輯現有訊息以更新狀態"""
        pass
    
    async def send_run_completed(self, message_id: int, run_info: Dict) -> None:
        """發送最終狀態更新，包含適當的 emoji"""
        pass
```

### 4. RunMonitor 類別

管理個別執行的監控任務。

```python
@dataclass
class ActiveRun:
    run_id: int
    message_id: int
    repo: str
    workflow: str
    branch: str
    html_url: str
    last_status: str = "in_progress"
    last_conclusion: Optional[str] = None

class RunMonitor:
    def __init__(self, gh_client: GitHubClient, notifier: TelegramNotifier, config: Config):
        self.gh_client = gh_client
        self.notifier = notifier
        self.config = config
        self.active_runs: Dict[int, ActiveRun] = {}
        self.monitoring_tasks: Dict[int, asyncio.Task] = {}
    
    async def start_monitoring(self, run_info: Dict, message_id: int) -> None:
        """為新執行創建監控任務"""
        pass
    
    async def _monitor_run(self, run_id: int) -> None:
        """監控單個執行直到完成"""
        pass
    
    async def stop_all(self) -> None:
        """優雅地停止所有監控任務"""
        pass
```

### 5. DiscoveryLoop 類別

主發現循環，輪詢所有儲存庫。

```python
class DiscoveryLoop:
    def __init__(self, gh_client: GitHubClient, run_monitor: RunMonitor, 
                 notifier: TelegramNotifier, config: Config):
        self.gh_client = gh_client
        self.run_monitor = run_monitor
        self.notifier = notifier
        self.config = config
        self._running = False
    
    async def start(self) -> None:
        """啟動發現循環"""
        pass
    
    async def stop(self) -> None:
        """停止發現循環"""
        pass
    
    async def _discovery_cycle(self) -> None:
        """執行單次發現循環"""
        pass
```

### 6. GHActionsBot 主類別

協調所有元件的主應用程式類別。

```python
class GHActionsBot:
    def __init__(self, config: Config):
        self.config = config
        self.gh_client = GitHubClient(config.github_token, config.github_username)
        self.notifier = TelegramNotifier(config.bot_token, config.chat_id)
        self.run_monitor = RunMonitor(self.gh_client, self.notifier, config)
        self.discovery_loop = DiscoveryLoop(
            self.gh_client, self.run_monitor, self.notifier, config
        )
    
    async def run(self) -> None:
        """運行機器人"""
        pass
    
    async def shutdown(self) -> None:
        """優雅關閉"""
        pass
```

## 資料模型

### ActiveRun 資料結構

```python
@dataclass
class ActiveRun:
    run_id: int           # GitHub Actions 執行 ID
    message_id: int       # Telegram 訊息 ID
    repo: str             # "owner/repo" 格式
    workflow: str         # 工作流程名稱
    branch: str           # 分支名稱
    html_url: str         # GitHub 執行 URL
    last_status: str      # "in_progress", "completed", "queued"
    last_conclusion: Optional[str]  # "success", "failure", "cancelled", None
    created_at: datetime  # 發現時間
```

### GitHub CLI 回應格式

**gh run list 回應：**
```json
[
  {
    "databaseId": 12345678,
    "displayTitle": "CI Pipeline",
    "headBranch": "main",
    "status": "in_progress",
    "conclusion": null,
    "url": "https://github.com/owner/repo/actions/runs/12345678",
    "workflowName": "CI",
    "triggeringActor": {
      "login": "username"
    }
  }
]
```

**gh run view 回應：**
```json
{
  "status": "completed",
  "conclusion": "success",
  "updatedAt": "2024-01-15T10:30:00Z",
  "url": "https://github.com/owner/repo/actions/runs/12345678"
}
```

### Telegram 訊息格式

**新執行通知：**
```html
🔄 <b>CI Pipeline</b> on <code>main</code> (owner/repo)
Status: starting... <a href="https://github.com/owner/repo/actions/runs/12345678">View</a>
```

**狀態更新：**
```html
📊 <b>CI Pipeline</b>/main
Status: in_progress (None)
Updated: 2024-01-15T10:30:00Z
```

**完成通知（成功）：**
```html
✅ <b>CI Pipeline</b>/main
Status: completed (success)
Updated: 2024-01-15T10:35:00Z
```

**完成通知（失敗）：**
```html
❌ <b>CI Pipeline</b>/main
Status: completed (failure)
Updated: 2024-01-15T10:35:00Z
```



## 正確性屬性

*屬性是應該在系統所有有效執行中保持為真的特徵或行為——本質上是關於系統應該做什麼的正式陳述。屬性作為人類可讀規格和機器可驗證正確性保證之間的橋樑。*

### Property 1: 配置載入一致性

*對於任何*有效的環境變數或 .env 檔案配置，ConfigLoader 應該正確載入所有配置值（BOT_TOKEN、CHAT_ID、GITHUB_TOKEN、GITHUB_USERNAME、REPOS），且載入的值應該與原始值完全匹配。

**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5**

### Property 2: 缺失配置錯誤處理

*對於任何*缺失必要環境變數的配置，ConfigLoader.load() 應該拋出 ValueError 異常，且異常訊息應該包含缺失變數的名稱。

**Validates: Requirements 1.7**

### Property 3: 儲存庫數量限制

*對於任何* REPOS 配置，如果儲存庫數量少於 3 個或超過 10 個，ConfigLoader 應該拋出 ValueError 異常。

**Validates: Requirements 1.8**

### Property 4: 儲存庫解析往返

*對於任何*有效的 "owner/repo" 格式儲存庫列表，將其轉換為逗號分隔字串後再解析，應該得到與原始列表相同的結果。

**Validates: Requirements 2.1**

### Property 5: 無效儲存庫過濾

*對於任何*包含有效和無效格式儲存庫的混合列表，validate_repos 應該只返回有效格式的儲存庫，且返回列表的長度應該小於或等於輸入列表的長度。

**Validates: Requirements 2.2, 2.3**

### Property 6: 使用者觸發過濾

*對於任何*工作流程執行列表和目標使用者名稱，過濾後的結果應該只包含 triggeringActor.login 與目標使用者名稱匹配的執行。

**Validates: Requirements 3.3**

### Property 7: 活躍執行儲存完整性

*對於任何*新發現的執行，儲存到 active_runs 後，應該能夠透過 run_id 檢索到完整的執行資訊（message_id、repo、workflow、branch）。

**Validates: Requirements 3.5**

### Property 8: 最大執行限制

*對於任何*活躍執行集合，active_runs 的大小應該永遠不超過 max_active_runs（20）。

**Validates: Requirements 3.6**

### Property 9: 訊息格式化完整性

*對於任何*有效的執行資訊，格式化後的 Telegram 訊息應該包含：workflow 名稱、branch 名稱、repo 名稱、狀態和 html_url。

**Validates: Requirements 4.1, 4.5**

### Property 10: 完成狀態 Emoji 正確性

*對於任何*完成的執行，如果 conclusion 為 "success"，格式化訊息應該包含 ✅；如果 conclusion 為 "failure" 或 "cancelled"，格式化訊息應該包含 ❌。

**Validates: Requirements 4.6, 4.7**

### Property 11: 執行完成清理

*對於任何*狀態為 "completed" 的執行，處理完成後應該從 active_runs 中移除，且 active_runs 中不應該存在該 run_id。

**Validates: Requirements 5.4**

### Property 12: 指數退避計算

*對於任何*連續錯誤次數 n，退避時間應該等於 min(initial_backoff * 2^n, max_backoff)，其中 initial_backoff=1 秒，max_backoff=60 秒。

**Validates: Requirements 6.1, 6.2**

## 錯誤處理

### 錯誤類型和處理策略

| 錯誤類型 | 處理策略 | 重試 | 日誌級別 |
|---------|---------|------|---------|
| 環境變數缺失 | 立即退出，顯示錯誤訊息 | 否 | ERROR |
| 無效儲存庫格式 | 跳過該儲存庫，繼續處理 | 否 | WARNING |
| gh CLI 執行失敗 | 指數退避重試 | 是 | WARNING |
| gh CLI 認證失敗 | 立即退出 | 否 | ERROR |
| Telegram API 錯誤 | 指數退避重試 | 是 | WARNING |
| Telegram 訊息編輯失敗 | 記錄錯誤，繼續監控 | 否 | WARNING |
| JSON 解析錯誤 | 記錄錯誤，跳過該回應 | 否 | ERROR |
| asyncio 任務取消 | 優雅清理 | 否 | INFO |

### 指數退避實現

```python
class ExponentialBackoff:
    def __init__(self, initial: float = 1.0, maximum: float = 60.0, multiplier: float = 2.0):
        self.initial = initial
        self.maximum = maximum
        self.multiplier = multiplier
        self.current = initial
    
    def next_delay(self) -> float:
        delay = self.current
        self.current = min(self.current * self.multiplier, self.maximum)
        return delay
    
    def reset(self) -> None:
        self.current = self.initial
```

### 優雅關閉流程

```mermaid
sequenceDiagram
    participant S as Signal Handler
    participant B as Bot
    participant DL as Discovery Loop
    participant RM as Run Monitor
    participant T as Tasks
    
    S->>B: SIGTERM/SIGINT
    B->>DL: stop()
    DL->>DL: _running = False
    B->>RM: stop_all()
    RM->>T: cancel() for each task
    T-->>RM: CancelledError
    RM->>RM: 清理 active_runs
    B->>B: 記錄關閉完成
```

## 測試策略

### 雙重測試方法

本專案採用單元測試和屬性測試相結合的方法：

- **單元測試**：驗證特定範例、邊界情況和錯誤條件
- **屬性測試**：驗證所有輸入的通用屬性

### 屬性測試框架

使用 **Hypothesis** 作為 Python 的屬性測試框架。

```python
from hypothesis import given, strategies as st, settings

# 每個屬性測試至少運行 100 次迭代
@settings(max_examples=100)
```

### 測試配置

- 每個屬性測試最少 100 次迭代
- 每個屬性測試必須引用設計文件中的屬性
- 標籤格式：**Feature: gh-actions-telegram-bot, Property {number}: {property_text}**

### 模擬 gh CLI 回應

測試模式下使用模擬回應：

```python
MOCK_RUN_LIST_RESPONSE = [
    {
        "databaseId": 12345678,
        "displayTitle": "Test CI",
        "headBranch": "main",
        "status": "in_progress",
        "conclusion": None,
        "url": "https://github.com/test/repo/actions/runs/12345678",
        "workflowName": "CI",
        "triggeringActor": {"login": "testuser"}
    }
]

MOCK_RUN_VIEW_RESPONSE = {
    "status": "completed",
    "conclusion": "success",
    "updatedAt": "2024-01-15T10:30:00Z",
    "url": "https://github.com/test/repo/actions/runs/12345678"
}
```

### 測試檔案結構

```
tests/
├── __init__.py
├── conftest.py              # pytest fixtures
├── test_config.py           # 配置載入測試
├── test_repo_parser.py      # 儲存庫解析測試
├── test_message_formatter.py # 訊息格式化測試
├── test_run_filter.py       # 執行過濾測試
├── test_backoff.py          # 指數退避測試
└── test_integration.py      # 整合測試
```

### 屬性測試範例

```python
# Feature: gh-actions-telegram-bot, Property 4: 儲存庫解析往返
@given(st.lists(
    st.from_regex(r'[a-z0-9-]+/[a-z0-9-]+', fullmatch=True),
    min_size=3, max_size=10
))
@settings(max_examples=100)
def test_repo_parsing_roundtrip(repos: List[str]):
    """對於任何有效的儲存庫列表，解析後應該得到相同的結果"""
    repos_str = ",".join(repos)
    parsed = ConfigLoader.validate_repos(repos_str)
    assert parsed == repos
```

### 單元測試範例

```python
def test_missing_bot_token_raises_error():
    """測試缺失 BOT_TOKEN 時拋出錯誤"""
    with pytest.raises(ValueError, match="BOT_TOKEN"):
        ConfigLoader.load(env={"CHAT_ID": "123", ...})

def test_invalid_repo_format_skipped():
    """測試無效儲存庫格式被跳過"""
    repos = ConfigLoader.validate_repos("valid/repo,invalid,another/valid")
    assert repos == ["valid/repo", "another/valid"]
```
