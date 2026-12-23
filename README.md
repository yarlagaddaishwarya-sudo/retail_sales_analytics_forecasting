# Retail Sales Analytics & Moving-Average Demand Forecasting Platform

A simple, beginner-friendly web application built with **Python Flask**, **Pandas**, **NumPy**, **Bootstrap 5**, **Chart.js**, and **Boto3**. It analyzes historical retail sales data, predicts next week's product demand using statistical moving-average techniques, measures accuracy, provides basic inventory insights, and is ready for **AWS cloud integration** (S3, DynamoDB, Lambda, EC2, IAM).

By default, the app runs completely offline in **Local / Mock Storage Mode** with a built-in sample dataset (`data/sample_sales.csv`) — no AWS account or external downloads needed.

### E-Commerce Retail Use Case
This platform uses an **online retail (e-commerce) electronics store** as its practical domain example. The built-in dataset tracks 16 weeks of sales for products such as **Wireless Mouse**, **USB-C Hub**, **Mechanical Keyboard**, **Bluetooth Headphones**, **Laptop Stand**, **Webcam HD 1080p**, **Portable SSD 1TB**, and **Desk LED Lamp** to demonstrate how moving-average forecasting helps online retailers track weekly demand, evaluate forecast accuracy, and plan restocking with AWS storage.

---

## 1. Quick Start (Run Locally)

### Prerequisites
- Python 3.10 or higher (tested on Python 3.12)

### Installation
```bash
cd retail-forecasting

# (Optional) Create and activate a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

# Install dependencies
python -m pip install -r requirements.txt
```

### Run the Application
```bash
python app.py
```

Open your browser and go to:
**http://127.0.0.1:5000**

---

## 2. Project Structure

```text
retail-forecasting/
├── app.py                     # Main Flask app and routes
├── config.py                  # Paths, constants, and env-based AWS config
├── requirements.txt           # Python dependencies
├── .env.example               # Template for optional environment variables
├── README.md                  # Documentation and AWS setup guide
├── data/
│   ├── sample_sales.csv       # Built-in 16-week e-commerce retail dataset (8 products)
│   └── inventory_stock.json   # Local persisted stock & min stock levels (created on save)
├── analytics/
│   ├── __init__.py
│   └── sales_analysis.py      # CSV validation, cleaning, aggregation, stats, inventory
├── forecasting/
│   ├── __init__.py
│   └── moving_average.py      # SMA, WMA, MAE, MAPE calculations
├── inventory/
│   ├── __init__.py
│   └── inventory_manager.py   # Local stock tracking & status classification
├── aws/
│   ├── __init__.py
│   ├── s3_storage.py          # Amazon S3 uploader/lister (+ local mock mode)
│   ├── dynamodb_storage.py    # DynamoDB / Lambda saver (+ local mock mode)
│   └── lambda_function.py     # Standalone AWS Lambda handler
├── templates/
│   ├── base.html                  # Responsive sidebar layout
│   ├── dashboard.html             # Module 1: Dashboard
│   ├── upload.html                # Module 2: Upload Dataset
│   ├── analytics.html             # Module 3: Sales Analytics
│   ├── forecasting.html           # Module 4: Demand Forecasting
│   ├── accuracy.html              # Module 5: Forecast Accuracy
│   ├── forecast_comparison.html   # Actual vs Predicted Sales Comparison
│   ├── inventory.html             # Module 6: Inventory Insights
│   ├── inventory_management.html  # Inventory Management (stock vs forecast)
│   └── aws_status.html            # Module 7: AWS Storage Status
├── static/
│   ├── css/style.css          # Light theme, soft blue & green accents
│   └── js/charts.js           # Reusable Chart.js helpers
└── uploads/                   # Stores user-uploaded CSV files locally
```

---

## 3. Application Modules

1. **Dashboard (`/`)**
   Displays total products, total sales revenue, average weekly sales, products requiring restocking, a weekly sales trend chart, restock alerts, top products, and recently saved forecasts.
2. **Upload Dataset (`/upload`)**
   Accepts `.csv` files (up to 5 MB), validates required columns (`Date`, `Product_ID`, `Product_Name`, `Quantity_Sold`, `Unit_Price`, `Total_Sales`), removes duplicate rows, handles missing values, parses dates, shows a cleaning summary, and previews the first 15 rows. Includes buttons to download the sample CSV or reset back to sample data.
3. **Sales Analytics (`/analytics`)**
   Shows product-wise total sales, total quantity sold, average weekly demand, min/max/standard deviation, weekly unit sales trends, and basic Pandas descriptive statistics.
4. **Demand Forecasting (`/forecasting`)**
   Lets you pick any product and moving-average window (2–6 weeks), calculates next week's demand using **SMA** and **WMA**, plots actual vs. predicted demand in Chart.js, displays the exact step-by-step formulas, and lets you save forecasts to DynamoDB (or local mock storage).
5. **Forecast Accuracy (`/accuracy`)**
   Evaluates historical one-step-ahead predictions against actual sales using **MAE** and **MAPE**, compares SMA vs. WMA across every product in a bar chart, and shows a week-by-week error breakdown table.
6. **Forecast Comparison (`/forecast-comparison`)**
   Compares matched historical weekly actual sales against one-step-ahead SMA and WMA predictions with a line chart, absolute difference, percentage error (`N/A` for zero-sale weeks), MAE comparison, and better-method summary.
7. **Inventory Insights (`/inventory`)**
   Uses WMA forecasts compared against each product's historical weekly average to flag **increasing**, **decreasing**, and **stable** demand trends, highlights products requiring restocking, and suggests simple target stock levels (`Predicted × 1.20`).
8. **Inventory Management (`/inventory-management`)**
   Lets you enter and save current stock and minimum stock levels locally in `data/inventory_stock.json`, compares them against SMA/WMA next-week forecasts, classifies stock status (*Sufficient Stock*, *Low Stock*, *Restock Required*), and recommends additional order quantities.
9. **AWS Storage Status (`/aws-status`)**
   Displays whether the app is running in Local Mock Mode or AWS Live Mode, lists stored CSV datasets (S3 or local mock), lists saved forecasts (DynamoDB or local mock), and summarizes AWS configuration without exposing any secret keys.

---

## 4. How Moving-Average Forecasting Works

### Simple Moving Average (SMA)
Takes the **equal average** of the last $n$ weeks of demand:

$$\text{SMA}_t = \frac{y_{t-n} + \dots + y_{t-2} + y_{t-1}}{n}$$

- Example (3-week window, recent sales `[46, 48, 50]`):
  `(46 + 48 + 50) / 3 = 48.00`
- Best when demand is relatively steady.

### Weighted Moving Average (WMA)
Gives **higher weights to more recent weeks** (using linear weights `1, 2, ..., n`):

$$\text{WMA}_t = \frac{\sum_{i=1}^{n} w_i \cdot y_i}{\sum_{i=1}^{n} w_i}$$

- Example (3-week window, weights `[1, 2, 3]`, recent sales `[46, 48, 50]`):
  `(1×46 + 2×48 + 3×50) / (1 + 2 + 3) = 292 / 6 = 48.67`
- Reacts faster than SMA when demand is clearly rising or falling.

### Accuracy Metrics
- **MAE (Mean Absolute Error):** Average absolute difference in units between actual and predicted sales (`avg(|Actual - Predicted|)`). Lower is better.
- **MAPE (Mean Absolute Percentage Error):** Average error expressed as a percentage of actual sales (`avg(|Actual - Predicted| / Actual) × 100%`). Lower is better. Weeks with `Actual == 0` are skipped to avoid division by zero.

---

## 5. Connecting to Real AWS Services

The application separates AWS code inside `aws/` and loads all configuration from environment variables (`config.py`). **Never hardcode AWS access keys in your source files.**

### Step 1: Create an Amazon S3 Bucket
1. Open the AWS Console → **S3** → **Create bucket**.
2. Choose a unique bucket name (e.g., `my-retail-sales-forecast-bucket`) and region (e.g., `us-east-1`).
3. Keep **Block all public access** enabled.

### Step 2: Create an Amazon DynamoDB Table
1. Open **DynamoDB** → **Create table**.
2. Table name: `RetailDemandForecasts`
3. Partition key: `forecast_id` (Type: **String**)
4. Leave billing mode as **On-demand**.

### Step 3: (Optional) Deploy the AWS Lambda Function
1. Open **Lambda** → **Create function** → **Author from scratch**.
2. Runtime: **Python 3.12**, Name: `SaveRetailForecast`.
3. Paste the code from `aws/lambda_function.py` into the Lambda editor and click **Deploy**.
4. Under **Configuration → Environment variables**, add:
   - `DYNAMODB_TABLE_NAME` = `RetailDemandForecasts`
5. Attach an IAM policy to the Lambda execution role allowing `dynamodb:PutItem` on your table ARN.

### Step 4: Configure Environment Variables
Copy `.env.example` to `.env`:
```env
STORAGE_MODE=aws
AWS_REGION=us-east-1
S3_BUCKET_NAME=my-retail-sales-forecast-bucket
DYNAMODB_TABLE_NAME=RetailDemandForecasts
LAMBDA_FUNCTION_NAME=SaveRetailForecast
USE_LAMBDA_FOR_FORECASTS=true
```
For local testing with AWS, configure credentials securely via the AWS CLI (`aws configure`) rather than putting keys inside Python files.

### Step 5: Deploy on Amazon EC2 (with IAM Role)
1. Create an **IAM Role** for EC2 with least-privilege permissions:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:PutObject", "s3:ListBucket"],
         "Resource": [
           "arn:aws:s3:::my-retail-sales-forecast-bucket",
           "arn:aws:s3:::my-retail-sales-forecast-bucket/*"
         ]
       },
       {
         "Effect": "Allow",
         "Action": ["dynamodb:PutItem", "dynamodb:Scan"],
         "Resource": "arn:aws:dynamodb:us-east-1:YOUR_ACCOUNT_ID:table/RetailDemandForecasts"
       },
       {
         "Effect": "Allow",
         "Action": ["lambda:InvokeFunction"],
         "Resource": "arn:aws:lambda:us-east-1:YOUR_ACCOUNT_ID:function:SaveRetailForecast"
       }
     ]
   }
   ```
2. Launch an Ubuntu EC2 instance, attach the IAM Role, and allow inbound TCP traffic on port `5000` (or `80` behind Nginx).
3. SSH into the instance, clone/upload the project, install dependencies, and run with Gunicorn:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   gunicorn -w 2 -b 0.0.0.0:5000 app:app
   ```

---

## 6. Possible Future Enhancements

- Add **Exponential Smoothing** (Holt / Simple Exponential Smoothing) for comparison against SMA and WMA.
- Support **multi-week forecasts** (e.g., 2–4 weeks ahead) and confidence intervals.
- Allow users to enter **current on-hand stock** per product for true reorder-point alerts.
- Add **custom WMA weights** so students can experiment with different weighting schemes.
- Automatically trigger AWS Lambda via an **S3 upload event** when a new CSV arrives.
- Export forecast reports and accuracy summaries as downloadable CSV/PDF files.
- Add simple user authentication (e.g., Amazon Cognito or Flask-Login) for multi-store teams.
