# ☕ 咖啡廳記帳網站（Python FastAPI + Vercel）

專為咖啡廳日常營運設計的輕量記帳網站，使用 **Python (FastAPI + SQLAlchemy + Jinja2 + Tailwind CSS + Chart.js)** 開發，支援先上傳至 **GitHub**，再一鍵部署到 **Vercel**。

## 功能特色

- **安全登入**：透過環境變數設定老闆帳密，保護店內帳務隱私。
- **快速記帳**：支援收入（每日營業額、咖啡豆/周邊、外送結算）與支出（原物料、杯材、房租水電、人事薪資等）。
- **營運儀表板**：自動統計本月總營收、總支出、淨利、原物料成本佔比，並提供每日收支趨勢圖與支出分類圓餅圖。
- **明細查詢與匯出**：支援月份/類型/分類篩選、編輯與刪除紀錄，以及一鍵匯出 **UTF-8 BOM CSV**（Windows Excel 直接開啟不亂碼）。

---

## 一、本機開發與測試

1. 安裝相依套件：
   ```powershell
   python -m pip install -r requirements.txt
   ```
2. 啟動本機伺服器：
   ```powershell
   python -m uvicorn api.index:app --reload
   ```
3. 打開瀏覽器前往 `http://127.0.0.1:8000`
   - 預設測試帳號：`admin`
   - 預設測試密碼：`cafe2026`
   - 本機測試時會自動產生 `cafe_local.db`（SQLite）保存資料。

---

## 二、上傳到 GitHub

1. 到 [GitHub](https://github.com) 建立一個新的 Repository（例如 `cafe-bookkeeping`）。
2. 在本機專案資料夾執行以下指令（或使用 GitHub Desktop 上傳）：
   ```powershell
   git init
   git add .
   git commit -m "Initial cafe bookkeeping app"
   git branch -M main
   git remote add origin https://github.com/你的帳號/cafe-bookkeeping.git
   git push -u origin main
   ```
   > 本專案已內建 `.gitignore`，會自動排除 `.env` 與本機測試資料庫 `*.db`，不會把密碼推上 GitHub。

---

## 三、部署到 Vercel（搭配免費雲端資料庫）

> ⚠️ **重要提醒**：Vercel 無法永久保存本機 SQLite 檔案，因此正式上線必須設定雲端 PostgreSQL 的 `DATABASE_URL`。

1. **申請免費雲端資料庫**：
   - 前往 [Neon](https://neon.tech)（或 [Supabase](https://supabase.com)）免費註冊並建立專案。
   - 複製連線字串（格式如：`postgresql://user:password@ep-xxx.aws.neon.tech/neondb?sslmode=require`）。
2. **部署至 Vercel**：
   - 前往 [Vercel](https://vercel.com) 登入並點擊 **Add New Project**，選擇你的 GitHub `cafe-bookkeeping` 倉庫。
   - 在 **Environment Variables** 區塊新增以下 4 個環境變數：
     - `DATABASE_URL`：貼上剛才複製的 PostgreSQL 連線字串
     - `ADMIN_USERNAME`：設定你的登入帳號（例如 `boss`）
     - `ADMIN_PASSWORD`：設定你的登入密碼（請設強一點的密碼）
     - `SECRET_KEY`：隨意輸入一串 32 字元以上的隨機英數字串
   - 點擊 **Deploy**，等待約 1 分鐘即可獲得專屬網址上線使用！
