# TikTok Shop 創作者成長分析：開發指南

> **給 Claude Code 的說明**
> 1. 開始寫程式前，先讀完整份指南。
> 2. 跟 Brett 溝通一律用**繁體中文**。程式碼、註解、README、報告用**英文**，因為要放 GitHub 給招募官看。
> 3. **絕對不可以捏造數據。** 開發階段可以用合成資料測試，但合成資料必須標記清楚，而且不能出現在最終結果、圖表或報告裡。
> 4. 不要寫任何爬蟲去抓 TikTok、Kalodata 或 FastMoss。資料由 Claude 在 Brett 的瀏覽器中逐頁讀取、照 3.3 的規則填進 CSV，Brett 抽查（實際做法記在 `collection_log.md`）。
> 5. 每個 Phase 做完，先讓 Brett 確認驗收條件，再進下一個 Phase。

---

## 1. 專案目的

### 為什麼做這個
Brett 要申請 TikTok **Creator Manager Graduate (TikTok Shop - Global Selling) - 2027 Start**（Los Angeles）。JD 要求的重點是：

- 管理帶貨創作者和經紀公司，推動 **GMV 成長**
- 協助創作者選品、規劃內容、優化電商策略
- 設計短期和長期的**創作者成長策略**
- 經營 **affiliate program**
- **分析創作者成效數據**（轉換、互動、內容表現），提出**可執行建議**
- 加分條件：直播帶貨或短影音電商經驗、把數據轉成成長策略的能力

Brett 有數據分析能力（Python 股票分析 dashboard）和創作者、品牌合作經驗，但**缺少電商經驗**。這個專案就是用來補這個缺口：

> 用真實的第三方數據，分析一個品類的 TikTok Shop 帶貨創作者，找出哪些因素和 GMV 表現有關，再寫成一份 Creator Manager 可以直接拿來用的**創作者成長建議**。

### 最終要用在哪
1. 履歷 Projects 區的一行 bullet，附 GitHub 連結
2. 面試時的故事素材（"Tell me about a time you used data to make a recommendation"）
3. Coffee chat 時可以傳給 TikTok 的人（例如 referral 聯絡人）請她給意見

### 時程
1 到 2 週。範圍刻意保持小，**完成度比功能多重要**。

---

## 2. 研究問題

分析圍繞這六個問題。每個問題都要有一張圖和一段結論。（Q6 視資料可得性而定）

| # | 問題 | 對應 JD 的哪一部分 |
|---|---|---|
| Q1 | **GMV 集中度**：前 20% 的創作者貢獻了多少 GMV？ | 決定 Creator Manager 該把時間花在誰身上 |
| Q2 | **各層級效率**：Nano、Micro、Mid 三層的 GPM、每位粉絲帶來的 GMV 有什麼差別？Mid 是不是比 Nano、Micro 更有效率？（Macro 樣本不足，見 3.3 決定） | 創作者成長策略、scaling creator supply |
| Q3 | **短影音和直播的比例**：各層級的 GMV 有多少來自直播？（**改為描述性**：主樣本 70 位中 65 位以短影音為主，只有 6 位有直播 GMV，無法比較「靠直播的表現比較好嗎」。2026-12-08 最初 38 位時是 35 位） | 直播帶貨、內容規劃 |
| Q4 | **上片頻率**：28 天內的影片數（含非帶貨影片），和總 GMV、每支上架影片 GMV 的關係是什麼？ | 內容規劃 |
| Q5 | **價格和佣金**：商品價格帶、佣金率，和 GMV 有沒有關係？ | 選品、affiliate program 佣金設定 |
| ~~Q6~~ | **（不做，見下方決定）跨境 vs 本地店家**：主要帶跨境商品（`seller_origin = cross_border`）的創作者，和帶本地商品的相比，價格帶、佣金率、GMV 有什麼差別？ | Global Selling 團隊的跨境店家 |

| Q7 | **內容類型（人工標註）**：開箱評測、教學示範、比較、生活情境、促銷等內容類型，單支影片 GMV 和 GPM 有什麼差別？ | 內容規劃、協助創作者優化內容 |

> **Q7 和 AI 功能**：Q7 原本計畫用 Claude API 分類影片標題（2026-12-08）。2026-12-09 改成 Brett 逐支看影片手動標註，見 5.「Phase 3.5」。AI 功能保留在 Phase 6「Ask the data」。

> **市場範圍（Brett 已決定，2026-12-08）**：只收**美國** TikTok Shop。不做抖音對比（平台和數據工具不同，數字不可比）。
> **Q6 的前提**：工具要能標出店家是跨境還是本地。如果 `seller_origin` 大多是 `unknown`（例如已知的少於 15 位），Q6 改成在 Limitations 說明，不硬做。
> **✅ 實際決定（2026-12-08）：不做 Q6。** 38 位的主要合作店家都標示為美國（`local`），沒有比較組。Limitations 要寫明：店家標示在美國不代表一定不是跨境賣家（跨境賣家常註冊美國公司）。
> **✅ 依真實資料調整（2026-12-08）**：GPM 改用 FastMoss 範圍中點（見 3.5）；Q3 改描述性；`videos_30d` 含非帶貨影片，`gmv_per_video` 解讀為「每支上架影片的 GMV」。

**最後的產出**：根據 Q1 到 Q5，針對「中腰部創作者怎麼往上成長」提出 **3 條建議**。每條建議都要附上數據證據、要追蹤的指標，以及 Creator Manager 可以怎麼執行（例如辦一個 campaign 或 program）。

---

## 3. 資料

### 3.1 品類選擇（Brett 決定）

| 選項 | 優點 | 缺點 |
|---|---|---|
| **A. 音訊電子產品 Audio Electronics**（耳機、喇叭、麥克風為主，樂器配件順便收） | 跟 Brett 的音樂背景連得上，面試故事更有說服力；耳機和喇叭是熱銷電子品類，樣本比純樂器多 | Macro 層（1M+）的人數可能不足 |
| **B. 美妝** | TikTok Shop 最大的品類之一，數據最多 | 故事比較普通，競爭者也常做 |

**✅ 已決定用 A（2026-12-08）。** 工具中對應的品類大約是「Phones & Electronics → Audio & Video」，實際的品類路徑記在 `collection_log.md`。

收錄標準：該創作者近 30 天的帶貨商品**以音訊產品為主**；如果只是偶爾掛一次耳機，就不收。判斷方式如下：

- **主規則**：近 28 天音訊品類 GMV ÷ 總 GMV ≥ **0.5**（四層統一），數值填進 `audio_gmv_share`。FastMoss 列表的 `GMV` 欄（只算勾選的音訊子品類）÷ `Total GMV` 欄即可算出
- **門檻決定過程**（2026-12-08）：一度改成 0.3，擴大篩選範圍後 Nano、Micro、Mid 在 0.5 都有 12 位以上，所以改回 0.5。Macro（1M+）全部 1,000 位只有 2 位 ≥ 0.5，見 Limitations
- **備用規則**（工具沒有逐一列出商品 GMV 時）：近 30 天 GMV 前 5 名的商品中，至少 3 個是音訊產品。`audio_gmv_share` 留空，在 `notes` 寫 `top5: 3/5 audio`
- **算音訊產品**：耳機、耳塞、喇叭、麥克風、音效卡、樂器配件（導線、調音器等）
- **不算**：手機、充電器、電腦周邊。有疑慮的商品依主要用途判斷，並寫在 `notes`
- **敏感度檢查**（Phase 3）：放寬到 `audio_gmv_share` ≥ 0.3 的合格名單重抽一次，重跑主要結果，看結論是否改變

人數不足時的備案：
- 只有 Macro 層不足 8 位：保留 A，有幾位收幾位，並在 Limitations 寫明
- 兩層以上不足 8 位：改用 B（美妝），並在 README 寫明原因

### 3.2 資料來源

- **Kalodata** 或 **FastMoss** 的免費試用（Brett 手動查詢、手動填寫）
- 這些是**第三方估計值**，不是 TikTok 官方數據。README 和報告都要寫清楚
- **原始資料不公開**：第三方工具的條款通常禁止轉發原始數據，所以 `data/raw/` 要放進 `.gitignore`。GitHub 上只放彙總後的結果和圖表

### 3.3 抽樣方法（很重要，避免倖存者偏差）

**不可以只抓排行榜前幾名。** 只看成功的創作者，會得出「大家都這樣做所以會成功」的錯誤結論。

做法是依粉絲數分成四層，每層抽 10 到 12 位：

| 層級 | 粉絲數 | 目標人數 |
|---|---|---|
| Nano | 1K 到 10K | 10 到 12 |
| Micro | 10K 到 100K | 10 到 12 |
| Mid | 100K 到 1M | 10 到 12 |
| Macro | 1M 以上 | 10 到 12 |

每一層的篩選條件：
1. 在工具裡用「品類 + 粉絲數區間」篩選
2. 只收過去 30 天至少有 1 支帶貨影片或 1 場帶貨直播的創作者
3. **不要只照 GMV 排序取前面幾位**，改成照工具的預設排序，從結果中每隔固定間隔取一位（例如每 3 位取 1 位）
4. 把實際用的篩選條件和取樣方法記在 `data/collection_log.md`

總共 40 到 48 位。

**✅ 實際決定（2026-12-08）：主分析用三層。**
- Nano 24、Micro 24、Mid 22 位，共 70 位，進入所有層級比較（Q1 到 Q5）。原本各 12 位（36 位），Brett 2026-12-10 決定擴大；Mid 只有 22 位，因為全部可見的 1,000 位裡只有這麼多符合條件（見 collection_log 第 7 節）
- Macro：可見的全部 1,000 位中，只有 2 位音訊佔比 ≥ 0.5。這 2 位只做個案描述，不進層級比較、不算進 Q1 集中度
- 這本身是一個發現：百萬粉帳號幾乎都是綜合型，音訊品類的帶貨主力在中腰部
- 報告要寫明：結論只適用於 100 萬粉以下；Q1 的集中度不含大網紅

### 3.4 資料欄位（Data Dictionary）

範本檔：`data/raw/creators_template.csv`

| 欄位 | 型別 | 說明 | 必填 |
|---|---|---|---|
| `creator_handle` | str | TikTok 帳號 | ✅ |
| `category` | str | 品類（例：`audio_electronics`） | ✅ |
| `followers` | int | 粉絲數 | ✅ |
| `gmv_30d_usd` | float | 近 30 天總 GMV（美元） | ✅ |
| `video_gmv_30d_usd` | float | 近 30 天短影音帶來的 GMV | 有就填 |
| `live_gmv_30d_usd` | float | 近 30 天直播帶來的 GMV | 有就填 |
| `items_sold_30d` | int | 近 30 天售出件數 | 有就填 |
| `videos_30d` | int | 近 30 天帶貨影片數 | ✅ |
| `lives_30d` | int | 近 30 天帶貨直播場數 | ✅ |
| `total_video_views_30d` | int | 近 30 天帶貨影片總觀看數 | 有就填 |
| `engagement_rate` | float | 互動率，用 0 到 1 的小數 | 有就填 |
| `avg_product_price_usd` | float | 主要帶貨商品的平均價格 | 有就填 |
| `avg_commission_rate` | float | 平均佣金率，用 0 到 1 的小數 | 有就填 |
| `main_content_type` | str | `video`、`live` 或 `mixed` | ✅ |
| `audio_gmv_share` | float | 近 30 天音訊商品 GMV 佔總 GMV 比例，0 到 1 的小數（見 3.1 收錄標準） | 有就填 |
| `seller_origin` | str | 主要合作店家是 `cross_border`、`local` 還是 `unknown`（對應 Global Selling 團隊） | 選填 |
| `data_source` | str | `kalodata` 或 `fastmoss` | ✅ |
| `collected_date` | date | 收集日期，格式 YYYY-MM-DD | ✅ |
| `notes` | str | 備註 | 選填 |

**缺值就留空，不要填 0。** 0 代表「真的是零」，空白代表「不知道」，兩者意義不同。

#### 影片層級資料（Q7 用）：`data/raw/creator_videos.csv`（不上傳）

每位創作者取 28 天內 3 支帶貨影片（依工具在創作者影片列表的預設排序，不足 3 支就有幾支收幾支）。

| 欄位 | 型別 | 說明 | 必填 |
|---|---|---|---|
| `creator_handle` | str | 必須出現在 `creators.csv` | ✅ |
| `video_rank` | int | 1、2、3（同一位創作者不可重複） | ✅ |
| `video_title` | str | 影片標題或文案，照工具顯示原文 | ✅ |
| `video_gmv_usd` | float | 該影片 GMV | 有就填 |
| `video_views` | int | 該影片觀看數 | 有就填 |
| `posted_date` | date | 發布日期 YYYY-MM-DD | 有就填 |
| `data_source` | str | `kalodata` 或 `fastmoss` | ✅ |
| `collected_date` | date | 收集日期 | ✅ |
| `notes` | str | 備註 | 選填 |

影片標題是第三方原始資料，**不公開**；GitHub 上只放分類後的彙總。

### 3.5 衍生指標（程式計算）

| 指標 | 公式 | 意義 |
|---|---|---|
| `tier` | 依 `followers` 分層 | Nano、Micro、Mid、Macro |
| `gpm` | 有觀看數時：`video_gmv_30d_usd / (total_video_views_30d / 1000)`；沒有時（FastMoss）：`(fm_video_gpm_low_usd + fm_video_gpm_high_usd) / 2`。另存 `gpm_low`、`gpm_high`、`gpm_source` | 每千次觀看帶來的 GMV，衡量內容的帶貨效率 |
| `gmv_per_follower` | `gmv_30d_usd / followers` | 粉絲變現效率 |
| `gmv_per_video` | `video_gmv_30d_usd / videos_30d` | 每支上架影片的平均產出（FastMoss 的 `videos_30d` 含非帶貨影片） |
| `live_share` | `live_gmv_30d_usd / gmv_30d_usd` | GMV 有多少比例來自直播 |
| `aov` | `gmv_30d_usd / items_sold_30d` | 平均客單價 |

分母是 0 或缺值時，結果設為 `NaN`，不可以報錯，也不可以填 0。

---

## 4. 技術規格

### 4.1 技術選擇
- Python 3.11 以上
- `pandas`、`numpy`、`scipy`（Spearman 相關係數）
- `matplotlib`（圖表，風格簡潔，可以放進報告）
- `pytest`（測試）
- 不需要資料庫，不需要網頁框架
- 選做：用單一靜態 HTML 檔做的互動 dashboard（參考 Brett 原本股票 dashboard 的形式）

### 4.2 資料夾結構

```
tiktok-shop-creator-analysis/
├── README.md                     # 英文，給招募官看
├── DEV_GUIDE.md                  # 本指南
├── requirements.txt
├── .gitignore                    # 一定要包含 data/raw/ 和 data/processed/
├── data/
│   ├── raw/
│   │   ├── creators_template.csv # 空白範本（這個可以上傳）
│   │   └── creators.csv          # Brett 填的真實資料（不上傳）
│   ├── sample/
│   │   └── synthetic_creators.csv # 合成測試資料，檔名要有 synthetic
│   ├── processed/                # 清理後的資料（不上傳）
│   └── collection_log.md         # 收集方法紀錄
├── src/
│   ├── validate.py               # 讀取和驗證 CSV
│   ├── metrics.py                # 衍生指標
│   ├── analysis.py               # Q1 到 Q5
│   ├── charts.py                 # 畫圖
│   └── make_synthetic.py         # 產生合成資料（只用在開發）
├── reports/
│   ├── figures/                  # 圖表 PNG
│   ├── summary_tables/           # 彙總表 CSV（可以上傳）
│   └── creator_growth_playbook.md # 最終報告（英文）
├── tests/
│   ├── test_validate.py
│   └── test_metrics.py
└── run_all.py                    # 一個指令跑完整個流程
```

### 4.3 執行方式
```bash
python run_all.py --data data/raw/creators.csv            # 用真實資料
python run_all.py --data data/sample/synthetic_creators.csv --synthetic  # 開發測試
```
用 `--synthetic` 執行時，每張圖的標題都要加上 **"SYNTHETIC DATA – NOT REAL"** 浮水印，輸出放到 `reports/_synthetic/`，不可以覆蓋真實結果。

---

## 5. 開發階段

### Phase 0：建立專案（半天）
- 建立資料夾結構、`requirements.txt`、`.gitignore`
- 把 `creators_template.csv` 放進 `data/raw/`
- 建立 `data/collection_log.md` 範本，欄位包括：使用工具、日期、品類、每層的篩選條件、取樣方法、遇到的問題

**驗收**：`git status` 看不到 `data/raw/creators.csv`。

### Phase 1：驗證和合成資料（半天）
- `validate.py` 要檢查：
  - 必填欄位不能空白
  - 數字欄位不能是負數
  - `engagement_rate` 和 `avg_commission_rate` 必須介於 0 和 1 之間（如果 Brett 填了 15 這種百分比，要提示他改成 0.15，不要自動轉換）
  - `video_gmv + live_gmv` 不可以明顯大於 `gmv_30d`（容許 5% 誤差，因為來源是估計值）
  - `creator_handle` 不可以重複
  - 每個層級的人數，少於 8 位時發出警告
- 驗證失敗時，列出是**哪一列、哪一欄、什麼問題**，用 Brett 看得懂的話
- `make_synthetic.py` 產生 48 筆合成資料，用來測試流程

**驗收**：故意放幾個錯誤的測試資料，驗證程式都能抓到，`pytest` 全部通過。

### Phase 2：衍生指標（半天）
- `metrics.py` 實作 3.5 的所有指標
- 測試要涵蓋：分母為 0、缺值、層級邊界值（例如剛好 10,000 粉絲要分到 Micro）

**驗收**：`pytest` 全部通過。

### ⏸ 暫停點：Brett 收集真實資料
Phase 2 做完以後，Brett 用 Kalodata 或 FastMoss 手動收集資料。這段大約需要 2 到 3 小時。Claude Code 在這段時間可以先用合成資料做 Phase 3 的程式，但**不可以寫任何結論**。

### Phase 3：分析和圖表（1 到 2 天）

統計原則（樣本只有 40 到 48 筆，一定要遵守）：
- 用**中位數和四分位距**，不要用平均數，因為 GMV 分布極度右偏
- 相關性用 **Spearman**，不要用 Pearson
- GMV、粉絲數這類數值的圖，用**對數座標**
- 每個層級只有 10 位左右，所以**只描述差異，不做顯著性檢定的結論**
- 所有結論都只能說「相關」，**不可以說「因為 X 所以 Y」**
- **信賴區間（Brett 已決定，2026-12-09）**：每個中位數、比例和 Spearman 係數都附 bootstrap 90% 區間。區間顯示「換一批同樣大小的樣本，這個數字可能落在哪裡」，是精確度，不是顯著性檢定。
  - 方法：percentile bootstrap，重抽 2,000 次，固定 seed 2026，每次重跑結果相同。
  - 重抽單位是創作者。Q7 的影片也以創作者為單位重抽，因為同一位創作者的影片彼此不獨立。
  - 層級之間的比較用「中位數比值」的區間（`q2_tier_ratios.csv`、`q7_ratio_vs_unboxing.csv`）。整個區間都在 1 的同一邊，才說兩組「在這個樣本裡分得開」；跨過 1 就寫「看不出差別」。
  - 報告寫法：數字後面附區間，例如「73%（90% CI 63% 到 79%）」。不寫「顯著」。

每個問題的產出：

| # | 圖表 | 彙總表 |
|---|---|---|
| Q1 | Pareto 曲線：創作者依 GMV 排序後的累積 GMV 比例 | 前 10%、20%、50% 的 GMV 佔比 |
| Q2 | 各層級 GPM 和 gmv_per_follower 的箱形圖 | 各層級的中位數和四分位距 |
| Q3 | 各層級 live_share 的長條圖（描述性；不做 live_share 和 GMV 的相關） | 各層級的直播 GMV 佔比 |
| Q4 | videos_30d 和 GMV 的散佈圖（對數座標，依層級上色） | Spearman 係數和樣本數 |
| Q5 | 價格帶和 GMV 的關係圖；佣金率和 GMV 的散佈圖 | Spearman 係數和樣本數 |
| ~~Q6~~ | 不做（全部為 local） | — |

圖表規格：
- 每張圖都要有標題、座標軸名稱和單位、資料來源和日期的註記（例："Source: Kalodata estimates, collected Dec 2026, n=46"）
- 顏色簡單一致，同一個層級在所有圖裡都用同一個顏色
- 存成 PNG，寬度至少 1600px

**驗收**：`python run_all.py` 一次產出所有圖表和彙總表，沒有錯誤。

**✅ 真實資料跑完後的決定（Brett，2026-12-09）**

起因：兩位創作者對結果影響很大，回 FastMoss 重新確認後，數字都沒有抄錯（見 `collection_log.md`）。
- **Nano creator A**：直播 GMV $43.2K，但直播的主打商品多半是製冰機，不是音訊產品。Nano 層「30% 的 GMV 來自直播」幾乎全靠這一位，拿掉他只剩 1%。
- **Mid creator C**：主打商品是 $999 的喇叭，但 FastMoss 的售出件數和 GMV 對不起來，所以平均客單價（AOV）約 $1,740 不可靠。

決定：
1. **兩位都留在主要分析。** 收錄規則是事先定好的，看了結果才排除，等於挑對自己有利的資料。
2. **加穩健度表** `robustness_leave_one_out.csv`：每個主要結果，輪流拿掉任一位創作者後的最小值和最大值。報告引用某個結果時，如果範圍很寬，就要說明。
   - 注意：Q1 拿掉一位後，「前 20%」的人數會從 8 位變成 7 位，所以全樣本的值可能落在範圍外面。這是正常的。
3. **Q3 改寫成「直播 GMV 集中在極少數創作者」。** 表和圖都附上「拿掉該層最大的直播創作者後」的比例。Limitations 要寫明：FastMoss 的直播 GMV 不分品類，可能包含非音訊商品。
4. **平均客單價（AOV）不放進報告。** 程式仍會計算。Limitations 寫明：FastMoss 的售出件數和 GMV 有時對不起來。

### Phase 3.5：人工內容分類和 Q7（已完成，2026-12-09）

> **改成方案 B（Brett 已決定，2026-12-09）**：影片標題太短，多半是黑五促銷文字，看不出內容類型，所以改由 Brett 逐支看影片手動標註。AI 分類不再是 Q7 的核心。之後可以另外做「標題能不能預測類型」的小實驗，要不要做之後再決定。

- **分類在標註前定案**，共 7 類：`unboxing_review`、`tutorial_demo`、`comparison`、`lifestyle_skit`、`performance_cover`、`promo_deal`、`other`。定義在標註表的 Instructions 分頁。
- **判斷規則**（標註時和 Brett 確認）：
  - 只看影片本身的畫面和口播，不看標題和 hashtag（例如 #blackfriday）。
  - 用說的介紹功能或規格，算 `unboxing_review`，可以沒有開箱；純展示外觀也算。
  - 實際操作、示範設定或真的播放聲音，而且占影片大部分，算 `tutorial_demo`。後製配樂不算播放。
  - 鏡頭焦點在人或場景、商品只是出現，算 `lifestyle_skit`。
  - 結尾說「連結在下面」不算 `promo_deal`；整支在講價格折扣才算。
  - 難以決定時選主要目的，`confidence` 填 `low`。
- **盲標**：標註表（`src/make_labeling_sheet.py` 產生 `data/raw/video_labels_manual.xlsx`，不上傳）只有連結、日期、標題和商品，不顯示 GMV 和觀看數。
- **範圍**：66 支音訊商品影片。10 支已無法觀看，標 `other`，不納入比較。實際使用 56 支，來自 26 位創作者，其中 14 支是低信心標註。
- **分析**（`src/labels.py`、`analysis.run_q7`、`charts.chart_q7`）：
  - 指標：每 1,000 次觀看的影片 GMV，以及單支影片 GMV。都用中位數和 IQR。
  - 一個類型至少要有 5 支影片、3 位創作者才計算中位數，否則只列數量。這個門檻是事先固定的。
  - 另外列出「只用高信心標註」的中位數作為穩健性檢查。
  - 中位數附 90% 區間（以創作者為單位重抽），並和 `unboxing_review` 比較中位數比值。
  - 產出：`q7_content_type.csv`、`q7_label_coverage.csv`、`q7_content_type.png`。逐支影片的表存在 `data/processed/`，不上傳。
- **Limitations 要寫**：
  - 影片是每位創作者賣最好的前幾支，不是隨機抽樣。
  - 收集期間是黑五。
  - 無法觀看的影片多半 GMV 較高，可能有偏差。
  - 類型和創作者層級有重疊，例如 `tutorial_demo` 多半是 Mid 層級。
  - 只描述差異，不推論因果。

**驗收**：`run_all.py` 產出 Q7 表格和圖；標註值不合法時程式會停止並列出問題。

### Phase 4：成長建議報告（1 天）（已完成，Brett 2026-12-12 驗收通過）

Claude Code 先根據**真實數據的結果**寫草稿，再由 Brett 修改。檔案：`reports/creator_growth_playbook.md`，英文。**不限頁數**（Brett 2026-12-10 決定）：6 張圖都放在正文對應的發現旁邊；Executive Summary 要能單獨讀完，給只看一頁的人。

結構：
1. **Executive Summary**（3 到 4 句）：分析了什麼、最重要的發現、建議是什麼
2. **Method**（短）：品類、樣本數、分層方法、資料來源、收集日期
3. **Key Findings**：Q1 到 Q5，每個問題一段加一張圖，**數字必須和彙總表完全一致**
4. **Recommendations for Mid-tier Creator Growth**：3 條建議，每條都包含：
   - 建議內容
   - 數據證據（引用哪個發現）
   - 要追蹤的指標（例如 GPM、live_share）
   - Creator Manager 可以怎麼執行（例如辦一個 campaign、一個 program、調整佣金策略）
5. **Limitations**：一定要寫
   - 數據是第三方估計值
   - 樣本小，只有一個品類、一個時間點
   - 只能說相關，不能推論因果
   - 取樣方法可能的偏差

**10 月穩健度檢查（Brett 2026-12-11 決定做，「開始收 10 月資料」）**
- 原因：主要資料的 28 天包含黑色星期五。用同一批 72 位創作者、2026-10-01 到 10-28 再讀一次。
- 程式：`src/october_check.py`（`run_all.py` 會一起跑），公開表 `oct_*.csv`；報告放在 Key Findings 後面的「Robustness Check」一節。
- 規則：層級沿用 12 月粉絲數；Q1 用全部 70 位，Q2 到 Q5 只用 10 月有 GMV 的 25 位；音訊佔比 = 排行榜音訊 GMV / 排行榜全品類 GMV（排行榜的 Total GMV 不跟自訂日期走）。
- 不報告的：10 月 GPM（觀看數定義不同，不能比）、10 月價格（只能用 GMV / 件數，也就是 AOV，依 Phase 3 決定 4 不放進報告）。
- 收集細節見 `collection_log.md` 第 8 節。

**10 月榜單輕量檢查（Brett 2026-12-12 決定做，「做輕量檢查」）**
- 原因：上面的 10 月檢查用的是同一批（從節日榜單選出的）創作者，只檢查了時段，沒檢查樣本。這次改從 10 月的音訊排行榜抽人，看 Q1 和 Q2 是否類似。
- 做法：三個粉絲層各讀第 1、21、41、61、81 頁（共 150 位），再用全品類搜尋每一位的 10 月 GMV。音訊佔比 ≥ 0.5 才算合格（也列出 ≥ 0.3）。
- 程式：`src/october_pool.py`（`run_all.py` 會一起跑），公開表 `oct_pool_*.csv`；報告寫在 Robustness Check 一節和 Limitations。
- 少於 2 人的層級，中位數和比值留空不報告。
- 收集細節見 `collection_log.md` 第 9 節。

**驗收**：報告裡的每一個數字，都能在 `reports/summary_tables/` 找到出處。用 `python -m src.check_report` 自動核對（每個數字對應到哪張表、哪一格都列在 `src/check_report.py`），`pytest` 也會跑這項檢查。改報告數字時要同步更新那份清單。

### Phase 5：GitHub 整理（半天）（已完成，Brett 2026-12-12 驗收通過；公開 repo：https://github.com/trippleway/tiktok-shop-creator-analysis）
- `README.md`（英文）：專案目的、研究問題、方法、主要發現（放 2 到 3 張最重要的圖）、限制、怎麼執行
- 確認 `data/raw/creators.csv` 和 `data/processed/` 沒有被 commit
- 確認 repo 裡找不到任何合成資料產生的結果被當成真實結果

**驗收**：用無痕視窗打開 GitHub repo，README 在 30 秒內能看懂這個專案在做什麼。

### Phase 6（選做）：互動 dashboard
單一靜態 HTML 檔，只用彙總後的資料，可以用層級篩選並查看各指標。部署到 GitHub Pages。只有在 Phase 1 到 5 都完成後才做。

**加上「Ask the data」（Brett 已決定要做）**：
- 只能根據 `reports/summary_tables/` 的彙總表回答，每個回答都要標出引用哪張表
- 問題超出資料範圍（例如問因果、問沒收集的品類）就拒答
- 不可以把 API key 放進前端；部署方式（Cloudflare Worker 中繼 / 訪客自帶 key / Claude artifact）待 Brett 決定

> **✅ 實作決定（2026-12-12）**：
> - 部署方式：**Cloudflare Worker 中繼**（Brett 決定）。API key 由 Brett 自己用 `wrangler secret put` 存進 Worker，Claude 不碰 key；費用由 Brett 的帳號支付。
> - 模型：`claude-haiku-5-5`，low effort。
> - 成本控管：每天上限 100 題（KV 計數）、問題最多 300 字、只接受 GitHub Pages 網域的請求。
> - 檔案：`src/build_dashboard.py` 從彙總表產生 `docs/index.html` 和 `worker/src/tables.js`。設定步驟寫在 `worker/README.md`。
> - `oct_price_definition_check`（GMV / units，也就是 AOV）不放進 dashboard 和 Ask，理由同 2026-12-09 決定 AOV 不放進報告。
>
> **✅ 改版（2026-12-12，Brett 決定）**：依 UX for the Masses〈10 guidelines for great Dashboard design〉重做版面（左側導覽、總覽在前、細節往下、圖表旁的 i 按鈕放說明），並加四個互動區塊：
> - **集中度曲線拖曳**：新增公開表 `q1_concentration_curve` 和 `oct_q1_concentration_curve`（Brett 同意）。只有排名、創作者占比和累積 GMV 占比，沒有金額、沒有帳號。只放網頁，不給 Worker（`PAGE_ONLY`），所以已部署的 Worker 不用為它重新部署。
> - **創作者定位器**：輸入粉絲數和 28 天 GMV，對照該層級 12 月的四分位數。只做定位，不做預測。
> - **十二月 / 十月切換**：只換成已公開的 `oct_` 表。十月沒有 GPM 和內容類型，就顯示「十月沒有這項資料」，不拿十二月的數字補。每張卡片的結論句兩個月份各寫一份，都對過表。
> - **拿掉任一位創作者**：只用 `robustness_leave_one_out` 的最小、全樣本、最大三個值，滑桿只停在這三點，不插值。
> - 順帶修正：`oct_q1_concentration` 的說明原本寫「25 位十月有 GMV 的創作者」，實際是全部 70 位。
>
> **✅ 依外部回饋調整（2026-12-13）**：
> - 加上「If I were the Creator Manager」區塊，放在總覽之後：三條建議沿用報告 Recommendations 的內容，各附證據、追蹤指標和執行方式。
> - 總覽的四個數字、四條主要發現和三條建議，改成在 build 時直接寫進 HTML（`{{token}}` 由 `page_numbers()` 從彙總表帶入）。原因：原本這些內容由 JavaScript 產生，不執行 JavaScript 的讀取工具（連結預覽、搜尋引擎、AI 閱讀工具）看到的是空白。建議裡的兩個前提（Q7 沒有內容類型勝出、Mid 層發片相關的區間含 0）如果資料改變，build 會報錯，不會默默寫出錯的句子。
> - 資料區間按鈕改名為「Dec 2026 (main)」「Oct 2026 (check)」。原本的「December」「October re-read」在網頁上沒有亂碼，但純文字讀取時會連成一串。

---

## 6. 履歷 bullet 範本

**全部做完、有了真實結果之後**才填。方括號內的內容都要換成真實數字。

> Analyzed [N] TikTok Shop [category] creators across four follower tiers using [Kalodata] data in Python, finding that [具體發現，例如 mid-tier creators generated X× the GMV per follower of macro creators]; translated findings into a creator growth playbook with three recommendations on [content mix / posting cadence / commission strategy]. [GitHub]

規則：
- 發現一定要是數據真的支持的
- 不寫「increased GMV」這種沒有發生的事，Brett 沒有實際操作任何創作者
- 這是分析專案，動詞用 Analyzed、Built、Identified、Recommended

---

## 7. 面試可以怎麼講（給 Brett 參考）

- **為什麼做**：我想了解 Creator Manager 每天會面對的問題，所以自己找數據來分析
- **怎麼避免偏差**：我刻意分層抽樣，不只看排行榜前幾名，因為只看成功的創作者會得到錯誤的結論
- **發現了什麼**：講一個最意外的發現
- **如果我是 Creator Manager 會怎麼做**：講第一條建議，以及要追蹤的指標
- **限制**：主動講數據是估計值、樣本小。主動承認限制會讓分析更可信

---

## 8. Brett 要做的事（Checklist）

- [x] 決定品類：A，音訊電子產品（Audio Electronics）
- [x] 申請 Kalodata 或 FastMoss 免費試用（FastMoss Pro 試用，約 2026-12-15/16 到期）
- [x] 照 3.3 的方法收集創作者資料，填進 `creators.csv`（最初 38 位，2026-12-08；2026-12-10 擴大到 72 位，主樣本 70 位；Brett 抽查 5 位、65 項全部一致，2026-12-09）
- [x] 填寫 `collection_log.md`（2026-12-13 補齊最後幾格：品類路徑、備用規則 0 位、沒有跳過的創作者）
- [x] 檢查 Phase 3 的圖表和結論合不合理（Phase 3 驗收時檢查；2026-12-13 Claude 再逐張對過 6 張圖和彙總表，沒有發現問題）
- [x] 修改 Phase 4 的報告，改成自己的語氣（Brett 2026-12-12 驗收報告；2026-12-13 決定沿用現在的文字，不另外改寫）
- [x] 確認 GitHub 上沒有原始資料（2026-12-13 檢查：`data/raw/` 只有空白範本，291 個創作者帳號都沒有出現在 repo 裡）
- [ ] 把 bullet 加到履歷（進行中：素材整理在本機的 `PROJECT_SUMMARY_FOR_RESUME.md`，不上傳）
