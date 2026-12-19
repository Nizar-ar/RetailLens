# RetailLens — Retail Business Intelligence Platform

<p align="center">
  <strong>Turn retail transaction data into actionable business insights.</strong>
</p>

<p align="center">
  Python · Streamlit · Pandas · Plotly · SQLite · Pytest
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue?logo=python" alt="Python">
  <img src="https://img.shields.io/badge/Framework-Streamlit-FF4B4B?logo=streamlit" alt="Streamlit">
  <img src="https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite" alt="SQLite">
  <img src="https://img.shields.io/badge/Testing-Pytest-0A9EDC?logo=pytest" alt="Pytest">
  <img src="https://img.shields.io/badge/Status-Portfolio%20Project-success" alt="Project status">
</p>

---

## Overview

**RetailLens** is a Python-based Business Intelligence platform designed to transform raw retail transaction data into meaningful business insights.

It provides an integrated environment for importing datasets, profiling and cleaning data, analyzing sales performance, segmenting customers, exploring SQL data, and generating analytical reports.

Built with a modular architecture, RetailLens combines data engineering, business intelligence, and interactive visualization in one application.

## Dashboard Preview

<!-- Add your real application screenshots to the screenshots/ folder -->

| Executive Dashboard | Data Cleaning |
|:---:|:---:|
| ![Dashboard](screenshots/dashboard.png) | ![Data Cleaning](screenshots/data-cleaning.png) |

| Sales Analytics | Customer Analytics |
|:---:|:---:|
| ![Sales Analytics](screenshots/sales-analytics.png) | ![Customer Analytics](screenshots/customer-analytics.png) |

## Key Features

### 1. Data Import & Profiling
- Import CSV and Excel datasets.
- Support for different CSV encodings and delimiters.
- Validate dataset structures and required columns.
- Standardize recognized column names.
- Detect missing values and data quality issues.
- Generate dataset profiling information.

### 2. Data Cleaning Engine
- Detect and remove duplicate records.
- Identify cancelled transactions.
- Handle missing values.
- Validate quantities and prices.
- Convert and validate date fields.
- Preview cleaning operations before applying them.
- Generate detailed cleaning reports.

### 3. Interactive Business Intelligence
Monitor business performance through interactive KPIs:

- Total Revenue
- Total Orders
- Total Customers
- Total Products
- Average Order Value
- Total Quantity Sold

Explore business performance through interactive Plotly visualizations:

- Revenue trends over time.
- Monthly sales performance.
- Top-performing products.
- Revenue by country.
- Sales by weekday and hour.
- Customer purchasing behavior.

### 4. Advanced Sales Analytics
- Month-over-month revenue growth.
- Average Order Value analysis.
- ABC/Pareto product analysis.
- Sales performance breakdowns.
- Revenue concentration analysis.

### 5. Customer Analytics
- RFM (Recency, Frequency, Monetary) analysis.
- Customer segmentation.
- Repeat customer analysis.
- One-time buyer identification.
- Top customer leaderboard.

### 6. SQL Explorer & Database Management
- SQLite database integration.
- Persistent dataset storage.
- Transaction management.
- Analytical SQL query templates.
- Read-only SQL query execution.
- Dataset switching and management.

### 7. Reporting & Export
Export business information in multiple formats:

- CSV
- Excel (.xlsx)
- PDF
- Markdown summaries

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application development |
| Streamlit | Interactive web interface |
| Pandas | Data manipulation and analysis |
| NumPy | Numerical operations |
| Plotly | Interactive visualizations |
| SQLite | Database and data persistence |
| OpenPyXL | Excel processing and reporting |
| FPDF2 | PDF report generation |
| Pytest | Automated testing |

## Project Architecture

```text
RetailLens/
│
├── app.py
├── config.toml
├── requirements.txt
├── README.md
├── LICENSE
├── .gitignore
│
├── src/
│   ├── data_loader.py
│   ├── data_cleaning.py
│   ├── analytics.py
│   ├── database.py
│   ├── visualizations.py
│   ├── report_generator.py
│   ├── config.py
│   └── ui_components.py
│
├── pages/
│   ├── 1_Dashboard.py
│   ├── 2_Data_Cleaning.py
│   ├── 3_Sales_Analytics.py
│   ├── 4_Customer_Analytics.py
│   ├── 5_Dataset_Manager.py
│   └── 6_SQL_Explorer.py
│
├── tests/
│   ├── test_data_loader.py
│   ├── test_cleaning.py
│   ├── test_analytics.py
│   ├── test_database.py
│   ├── test_report_generator.py
│   └── test_visualizations_and_pages.py
│
├── assets/
├── data/
├── reports/
└── screenshots/
```

## Getting Started

### Prerequisites

- Windows, Linux, or macOS.
- Python 3.10 or newer (use a version compatible with your dependencies).
- Git.

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/RetailLens.git
cd RetailLens
```

### 2. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Launch RetailLens

```bash
python -m streamlit run app.py
```

Open the local application:

```text
http://localhost:8501
```

## Dataset

RetailLens can be tested using real-world retail transaction datasets.

**Recommended dataset: UCI Online Retail**

Source: [UCI Machine Learning Repository — Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail)

Another useful dataset:

[UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii)

Download a dataset and import its CSV or Excel file through the application.

Dataset compatibility depends on the available columns and supported schema mappings. Some advanced metrics require specific fields, such as customer identifiers and transaction dates.

The datasets belong to their respective publishers and are not included in this repository.

## Testing

RetailLens includes an automated test suite using Pytest.

Run:

```bash
python -m pytest -v
```

**Initial development test results:**
- 17 tests passed.
- 0 failures.
- 0 warnings.

These results represent the initial reported test run; run the suite again after making changes.

## Security & Data Handling

- SQL Explorer uses read-only query restrictions.
- Input datasets are validated before processing.
- Local database files and virtual environments should not be committed.
- Uploaded business data should be treated as potentially sensitive.
- Do not upload confidential customer or company information to public repositories.

## Future Improvements

Potential future development:

- More flexible intelligent column mapping.
- Additional industry-specific dataset support.
- Sales forecasting using machine learning.
- Anomaly detection.
- Automated business insight generation.
- User authentication and role management.
- Cloud deployment.
- Additional database integrations.

## Author

**Nizar Fathi**

Computer Science Student — Information Systems Engineering

Interests:
- Data Analytics
- Business Intelligence
- Python Development
- Data Engineering
- Database Systems

## License

This project is distributed under the MIT License.

See [LICENSE](LICENSE) for details.

---

<p align="center">
  <strong>RetailLens — From Raw Data to Business Intelligence.</strong>
</p>