# AI Data Analyst: CSV to email report (n8n)

An n8n workflow that turns a CSV file into a formatted data analysis report delivered by email. You upload a file through a web form. The workflow profiles the file with plain code, then sends it to the OpenAI API, where Code Interpreter runs Python (pandas) on the data. The email that comes back covers data quality checks, the top five findings, charts and a list of figures to verify.

The design follows the way I signed off results as a laboratory technical signatory: **data quality first, assumptions stated, every number traceable, and a human check before anything is shared.** Counts, totals and chart values are calculated by the workflow itself, not by the AI.

![Workflow running](screenshots/demo.gif)

*A run from start to finish: upload the CSV in the form, then all 8 steps complete in about 2 minutes and the report is emailed.*

![Report email](screenshots/email-report-top.jpg)

*Top of the email produced from the World Layoffs dataset (2,361 rows).*

---

## How it works

```mermaid
flowchart LR
    A[Upload CSV form] --> B[Prepare file]
    B --> C[Profile CSV<br/>counts and totals in code]
    C --> D[Upload CSV to OpenAI<br/>POST /v1/files]
    D --> E[OpenAI analysis engine<br/>POST /v1/responses<br/>Code Interpreter]
    E --> F[Read analysis<br/>parse JSON]
    F --> G[Build email<br/>HTML + charts]
    G --> H[Email report<br/>Gmail SMTP]
```

![Workflow run](screenshots/workflow-run-success.png)

| # | Node | Type | What it does |
|---|------|------|--------------|
| 1 | Upload CSV form | Form Trigger | Web form with a single CSV upload field. Shows a "report will be emailed" message on submit. |
| 2 | Prepare file | Code | Renames the uploaded file to a fixed binary key (`data`) so the next nodes always find it. |
| 3 | Profile CSV | Code | Parses the CSV with plain JavaScript and calculates rows, columns, exact duplicates, missing values per column and the total of every numeric column. No AI is involved. |
| 4 | Upload CSV to OpenAI | HTTP Request | Uploads the file to the OpenAI Files API (`purpose: user_data`) and returns a file ID. |
| 5 | OpenAI analysis engine | HTTP Request | Calls the Responses API with `gpt-5.4-mini` and the Code Interpreter tool. The model writes and runs pandas code on the file and receives the verified figures from step 3 as fixed facts. Retries up to 3 times. |
| 6 | Read analysis | Code | Extracts the model's answer and parses the structured JSON (title, KPIs, columns, data quality, findings, chart choices, next steps, checks). |
| 7 | Build email | Code | Calculates every chart value from the file, then builds a Gmail-safe HTML email (tables and inline styles) with KPI tiles, finding cards, status labels and chart images. |
| 8 | Email report | Send Email (SMTP) | Sends the report through Gmail. |

### What the report contains

1. **Summary and KPI tiles**: rows, columns, duplicates, totals.
2. **Key findings**: five findings, each with the number behind it.
3. **Charts**: the model chooses what to chart, for example "total layoffs by country, top 10" or "monthly total layoffs". The workflow calculates the values from the file. Each chart has a title and axis labels, with a table of exact values underneath.
4. **Data quality**: each check with an OK / Check / Issue status.
5. **Verified figures**: rows, duplicates, missing values and column totals, calculated by the workflow without AI.

   ![Verified figures](screenshots/email-verified-figures.jpg)

6. **Columns in the file**: type, missing values and a note per column.
7. **Assumptions**
8. **Recommended next steps**
9. **Checks to confirm**: figures a person should verify against the source.

### Design decisions

- **Numbers in code, words from the AI.** The model is good at describing data and choosing what matters, but it got totals and monthly figures wrong during testing (see Validation). Counts, totals and chart values are therefore calculated by Code nodes. The AI writes the narrative and decides what to show.
- **Structured output instead of free text.** The model returns one JSON object, and n8n builds the email from it. The format stays the same on every run, and Markdown symbols (`##`, `**`) never leak into the email.
- **Code nodes instead of a second AI agent** for parsing, checking and formatting. They are deterministic, cheaper and easier to debug.
- **Charts as hosted images (QuickChart)**, because Gmail does not display base64 images inside an email. Only the aggregated chart values are sent to QuickChart, not the CSV file.
- **Human review built in.** Every email carries a "draft for human review" banner and a "Checks to confirm" list.

---

## Validation

I recomputed the figures from the raw CSV with pandas ([`docs/validate_figures.py`](docs/validate_figures.py)) and compared them with each test run.

| Figure | Recomputed | Run 1 (AI only) | Run 2 (with Profile CSV) |
|--------|-----------:|----------------:|-------------------------:|
| Rows | 2,361 | 2,361 ✅ | 2,361 ✅ |
| Rows with no `total_laid_off` | 740 | 740 ✅ | 740 ✅ |
| Exact duplicate rows | 5 | 5 ✅ | 5 ✅ |
| United States total layoffs | 256,474 | 256,474 ✅ | – |
| Highest month (January 2023) | 84,714 | 84,714 ✅ | 84,714 ✅ |
| **Total recorded layoffs** | **386,379** | **362,886 ❌** | **386,379 ✅** |
| **Monthly trend (37 months)** | sums to 385,879 | **values wrong and stopped at Feb 2022 ❌** | **most months wrong ❌** (e.g. Mar 2022: 61,425 vs 5,714) |

**What I changed as a result:**

- After run 1, I added the **Profile CSV** node. Totals are calculated in code and given to the model as fixed facts, which fixed the total in run 2.
- Run 2 showed that the model also invented most of the monthly chart values, even with the correct total. So the model now only chooses *what* to chart, and the **Build email** node calculates every chart value from the file. I tested this calculation against pandas on the same file:
  - Top countries: United States 256,474, India 35,993, Netherlands 17,220
  - Monthly: March 2022 5,714, January 2023 84,714
  - Industries by row count: Finance 284, Retail 195

  All of these matched.

The lesson: an AI model's numbers need checking even when it runs real code. The finding cards are still written by the model, so the report keeps its review banner and "Checks to confirm" list.

---

## Troubleshooting log

| Problem | Cause | Fix |
|---------|-------|-----|
| `Credentials not found` on the HTTP nodes | The imported workflow had no API credential attached | Created the OpenAI credential in n8n and selected it on every HTTP node |
| Report showed `##`, `###` and `**` as plain text | The model wrote Markdown, and the email cannot render it | Switched to structured JSON output, plus a clean-up step that strips any leftover Markdown |
| A stray "Download the chart" line appeared in the report | The model linked to a file in its sandbox | Removed file charts. Charts are now drawn from values the workflow calculates |
| `400 Request blocked.` from the Responses API | An intermittent rejection on OpenAI's side; the same request passed on a rerun | Turned on **Retry On Fail** (3 tries, 5 seconds apart) on the analysis node |
| `The service refused the connection – perhaps it is offline` on *Email report* | The SMTP credential had no host or port, so n8n tried to send through the local machine | Host `smtp.gmail.com`, port `465`, SSL/TLS on, with a Gmail **app password** |
| Trend chart stopped at February 2022 | The email builder limited line charts to 24 points | Line charts now cover the full date range |
| Total recorded layoffs was wrong (362,886 instead of 386,379) | Model calculation error | Added the **Profile CSV** node, which calculates totals in code and passes them to the model as fixed facts |
| Monthly chart values were wrong (most of 37 months) | The model produced chart values that did not match the data | The model now only names the chart, columns and grouping. The workflow calculates the values from the file |

---

## Run it yourself

### 1. Start n8n with Docker

```bash
docker volume create n8n_data
docker run -it --rm --name n8n -p 5678:5678 \
  -e GENERIC_TIMEZONE="Africa/Johannesburg" -e TZ="Africa/Johannesburg" \
  -v n8n_data:/home/node/.n8n n8nio/n8n
```

Open http://localhost:5678. Workflows and credentials are kept in the `n8n_data` volume, so they survive stopping Docker.

### 2. Import the workflow

**Workflows → Import from File →** [`workflow/ai-data-analyst.json`](workflow/ai-data-analyst.json)

### 3. Add credentials

| Credential | Where | What you need |
|-----------|-------|---------------|
| OpenAI | *Upload CSV to OpenAI*, *OpenAI analysis engine* | An API key from platform.openai.com with credit on the account |
| SMTP | *Email report* | Host `smtp.gmail.com`, port `465`, SSL/TLS on, your Gmail address, and an app password from myaccount.google.com/apppasswords (needs 2-Step Verification) |

Change **From Email** and **To Email** in the *Email report* node to your own address.

### 4. Run

Click **Execute**, upload a CSV in the form that opens and check your inbox after 1–3 minutes. To keep a permanent form link, publish the workflow and use the production form URL. This only works while n8n is running.

### Cost

One run on the 170 KB layoffs file uses `gpt-5.4-mini` plus a Code Interpreter container session, which comes to a few US cents.

---

## Data

The test data is the public **World Layoffs** dataset (`layoffs.csv`) from Alex the Analyst's [MySQL-YouTube-Series](https://github.com/AlexTheAnalyst/MySQL-YouTube-Series). I cleaned the same dataset with SQL in [world-layoffs-sql-cleaning](https://github.com/Lindokuhle-Nqwala/world-layoffs-sql-cleaning).

## Limitations

- The finding cards are written by the model and can still contain errors, so the report needs a human check before it is shared.
- The file is sent to OpenAI for processing, so don't use this on confidential data without the right agreement in place.
- Profile CSV holds the whole file in memory, which suits files of up to tens of thousands of rows.
- Dates in `m/d/yyyy` and `yyyy-mm-dd` formats are recognised for trend charts.
- It runs on a local n8n instance. The form is only available while Docker and n8n are running.

## Next steps

- **A data cleaning node before the analysis**, applying the same steps as my [SQL cleaning project](https://github.com/Lindokuhle-Nqwala/world-layoffs-sql-cleaning) so everything downstream works on clean data:
  - remove exact duplicates
  - trim spaces
  - standardise labels (for example "United States." → "United States", and Crypto / Crypto Currency / CryptoCurrency → Crypto)
  - convert text dates to real dates
  - treat `NULL` text as missing

  The report would then show a before-and-after table of what was cleaned.
- An approval step (send-and-wait) before the report goes to anyone else.
- A check that compares the numbers in the model's finding cards with the verified figures and flags any mismatch automatically.
- Scheduled runs on a shared folder instead of a manual upload.
