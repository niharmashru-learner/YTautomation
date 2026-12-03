# Brain Challenge: setup guide (Google Sheet + Drive + GitHub)

```
Google Sheet  ← aapka control panel (questions, SEO, status, links)
     ▲   │
     │   ▼   roz 02:00 IST
GitHub Actions  →  3 videos banata hai + quality check  →  Google Drive
     │
App page (phone / laptop)  →  download, copy title/caption, posted mark, retry
YouTube (optional)  →  har video apne slot time pe auto-publish
```

Sab free hai: Google Drive (15 GB), GitHub private repo (2,000 min/month, humein lagbhag 300 chahiye).
Total setup time: lagbhag 40 min. Laptop pe karna aasaan rahega.

---

## Step 1. Google Sheet banao (5 min)

1. drive.google.com kholo → **New → File upload** → `Brain_Challenge_Google_Sheet.xlsx` choose karo.
2. Uploaded file pe double-click → upar **File → Save as Google Sheets**.
   Ab ek nayi Google Sheet khulegi. Isi ko use karna hai; purani .xlsx delete kar sakte ho.
3. Tabs check karo: **Content** (60 videos), **Ideas**, **Log**, **Settings**.

## Step 2. Apps Script lagao (10 min)

1. Usi Google Sheet mein: **Extensions → Apps Script**.
2. `Code.gs` mein jo bhi likha hai sab delete karo → mera `Code.gs` poora paste karo.
3. Left side **Files ke saamne +** → **HTML** → naam `Index` (bina .html) → andar ka sab delete karke mera `Index.html` paste karo.
4. **Save** (Ctrl+S).
5. Upar function dropdown mein **setup** select karo → **Run**.
   - Google permission maangega → **Review permissions** → apna account → "Google hasn't verified this app" aaye to **Advanced → Go to … (unsafe)** → **Allow**. Ye aapka khud ka script hai, isliye safe hai.
6. Sheet ke **Settings** tab mein jao:
   - `API_KEY` apne aap bhar gaya hoga. Ye secret hai, kisi ko mat dena.
   - `APP_PIN` mein apna 4–8 digit PIN likho (app kholne ke liye).
7. Apps Script mein **Deploy → New deployment** → gear icon → **Web app**
   - Execute as: **Me**
   - Who has access: **Anyone**   (app PIN se protected hai, API key se GitHub)
   - **Deploy** → jo **Web app URL** mile (…/exec pe khatam hota hai) use copy karke rakh lo.

## Step 3. GitHub repo (10 min)

1. github.com → **New repository** → naam `brain-challenge` → **Private** → Create.
2. `brain-challenge-repo.zip` unzip karo, us folder mein terminal kholo:
   ```bash
   git init
   git add .
   git commit -m "Brain Challenge"
   git branch -M main
   git remote add origin https://github.com/APNA-USERNAME/brain-challenge.git
   git push -u origin main
   ```
3. Repo → **Settings → Actions → General → Workflow permissions → Read and write permissions** → Save.
4. Repo → **Settings → Secrets and variables → Actions → New repository secret**, do secrets:

   | Name | Value |
   |---|---|
   | `APPS_SCRIPT_URL` | Step 2.7 wala Web app URL |
   | `APPS_SCRIPT_KEY` | Settings tab ka `API_KEY` |

## Step 4. Pehla test (10 min)

Repo → **Actions → Daily render → Run workflow** → `date` = `2026-12-03` → **Run**.

Pehli baar voice model download hota hai, isliye 10–15 min lag sakte hain. Uske baad check karo:
- Run green ✓
- Google Drive mein folder **Brain Challenge Videos / 2026-12-03** with 3 videos
- Sheet mein BC-001, 002, 003 ka Status **READY** + Video Link

Iske baad roz 02:00 IST pe apne aap chalega.

## Step 4b. "⚡ Generate now" button chalu karo (3 min)

Isse app se turant video bana sakte ho, 02:00 ka wait nahi.

1. github.com → apni photo → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**
   - Repository access: **Only select repositories** → `brain-challenge`
   - Permissions: **Actions → Read and write** (bas itna)
   - Generate → token copy karo.
2. Sheet ke **Settings** tab mein:
   - `GITHUB_REPO` = `APNA-USERNAME/brain-challenge`
   - `GITHUB_TOKEN` = abhi wala token
3. App mein har video pe **⚡ Generate now**, aur din ke upar **⚡ Generate this day's videos now** button hai.
   Dabane ke baad status **QUEUED** dikhega. 5–10 min baad **↻ Refresh** dabao → **READY** + Download.
   Ek video pe do baar dabane se do baar nahi banegi (20 min ka lock).

## Test video (TEST-001)

Sheet ki pehli row **TEST-001** hai: aaj (3 Dec) 12:00, average-speed puzzle. Poora system check karne ke liye:
- App mein TEST-001 pe **⚡ Generate now** dabao (ya GitHub → Run workflow → `ids` = `TEST-001`).
- 10–15 min baad (pehli baar model download hota hai): Drive mein video, Sheet mein READY, app mein Download.
- YouTube ON ho to bhi TEST video hamesha **private** jayegi, kabhi public nahi.
- Test ho jaye to Sheet se TEST-001 row delete kar do.

## Step 5. Phone pe app (2 min)

1. Phone ke Chrome mein Step 2.7 wala Web app URL kholo → PIN daalo.
2. Chrome menu **⋮ → Add to Home screen**. Ab home screen pe icon hai, app jaisa khulega.
   Laptop pe bhi wahi URL chalega.

Note: video download/preview Google Drive se hota hai, isliye phone pe usi Google account se logged in rehna.

## Step 6 (optional). YouTube auto-upload

1. Apps Script editor → left side **Services +** → **YouTube Data API v3** → **Add**.
2. **setup** function ek baar phir Run karo → YouTube permission Allow karo.
3. **Deploy → Manage deployments → ✏️ edit → Version: New version → Deploy** (URL same rahega).
4. Sheet Settings mein `YT_AUTO_UPLOAD` = `TRUE`.
   - `YT_MODE` = `scheduled`: video 02:00 baje private upload hogi aur apne slot time (08:30 / 13:30 / 18:30) pe YouTube khud public kar dega.
5. Pehle app mein kisi ek video pe **Upload to YouTube** daba ke test kar lo.

Dhyan do: Sheet aur YouTube channel **same Google account** pe hone chahiye. Ek video kabhi do baar upload nahi hogi.

---

## Roz ka kaam (5 min)

1. App kholo → **Today** → teen videos.
2. Har video: **⬇ Download video** → Instagram pe post → **Copy IG caption** se caption paste.
3. App mein **Posted on Instagram** tick karo.
4. YouTube auto ON hai to kuch nahi karna. OFF hai to **Copy YT title / description / tags** se manually upload karo.

## Kuch galat ho to

- App ke **Issues** tab mein FAILED/BLOCKED dikhega, reason ke saath.
- **↻ Retry this video** dabao → agli run mein dobara banega (same question, duplicate nahi).
- Turant chahiye to GitHub → Actions → Daily render → Run workflow → `ids` = `BC-005`, force ✓.
- GitHub failed run pe aapko email bhi bhejta hai.

## Edit karna

- App mein **Details / edit** se title, description, tags, caption, notes badal sakte ho. Sheet mein seedha bhi.
- Question, options aur answer app mein locked hain, kyunki har answer production se pehle verify hota hai. Inhe badalna ho to Claude ko bolo.

## Naye ideas (har 20 din)

Sheet ke **Ideas** tab mein agle ideas daalo (sirf question bhi chalega) → Claude ko bolo "next batch".
Claude answers verify karega, script, SEO aur animations banayega, aur Sheet + GitHub update karega.

## Code update hone pe

Agar Claude `Code.gs` ya `Index.html` badle: Apps Script mein paste karo → **Deploy → Manage deployments → edit → New version → Deploy**.
Baaki code GitHub pe push hota hai, kuch aur nahi karna.
