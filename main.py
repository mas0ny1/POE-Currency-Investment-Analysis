import sys
import requests
import pandas as pd
import numpy as np
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QLabel
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor

# Scoring weights (now more balanced since we're using standardized scores)
W_PERCENT_CHANGE = 1.0    # Weight for price change
W_VALUE = 1.0            # Weight for current value
W_VOLUME_TREND = 1.0     # Weight for volume trend

def fetch_currency_data():
    url = "https://poe.ninja/poe1/api/economy/exchange/current/overview?league=Keepers&type=Currency"
    response = requests.get(url)
    response.raise_for_status()
    return response.json()

def standardize_scores(values):
    """Standardize values using z-score (mean=0, std=1)"""
    if not values:
        return []
    values = np.array(values)
    mean = np.mean(values)
    std = np.std(values)
    if std == 0:
        return np.zeros_like(values)
    return (values - mean) / std

def calculate_volume_trend(sparkline_data, name=""):
    """Calculate the trend in volume using the last 3 data points"""
    if not sparkline_data or None in sparkline_data:
        return 0, []
    
    # Get last 3 days of data
    recent_data = sparkline_data[-3:]
    recent_data = [x for x in recent_data if x is not None]
    if len(recent_data) < 2:
        return 0, []
    
    # Calculate the changes between consecutive points
    changes = []
    for i in range(1, len(recent_data)):
        daily_change = recent_data[i] - recent_data[i-1]
        changes.append(daily_change)
    
    avg_change = np.mean(changes) if changes else 0
    return avg_change, changes

def compute_scores_for_all_items(data):
    """Compute standardized scores for all items at once"""
    items = [item for item in data["lines"] if item.get("volumePrimaryValue", 0) >= 5000]
    
    # Extract raw values for each component
    percent_changes = [item.get("sparkline", {}).get("totalChange", 0) for item in items]
    values = [np.log1p(item.get("primaryValue", 1)) for item in items]  # Log transform values
    volume_trends = [calculate_volume_trend(
        item.get("sparkline", {}).get("data", []),
        item.get("id", "Unknown")
    )[0] for item in items]
    
    # Standardize each component
    std_percent_changes = standardize_scores(percent_changes)
    std_values = standardize_scores(values)
    std_volume_trends = standardize_scores(volume_trends)
    
    return list(zip(items, std_percent_changes, std_values, std_volume_trends))

def compute_score(item, std_components):
    _, std_percent_change, std_value, std_volume_trend = std_components
    
    score = (
        W_PERCENT_CHANGE * std_percent_change +
        W_VALUE * std_value +
        W_VOLUME_TREND * std_volume_trend
    )
    return score, std_percent_change, None, std_value, std_volume_trend

def analyze_currency():
    data = fetch_currency_data()
    results = []

    # Compute standardized scores for all items
    scored_items = compute_scores_for_all_items(data)
    
    for item_data in scored_items:
        item = item_data[0]
        score, std_price_change, std_volume, std_value, std_volume_trend = compute_score(item, item_data)
        
        # Get raw values for display
        value = item["primaryValue"]
        volume = item.get("volumePrimaryValue", 0)
        percent_change = item.get("sparkline", {}).get("totalChange", 0)
        avg_trend, daily_changes = calculate_volume_trend(
            item.get("sparkline", {}).get("data", []),
            item.get("id", "Unknown")
        )
        
        # Format daily changes for display
        daily_trend_str = ", ".join(f"{change:+.1f}%" for change in daily_changes) if daily_changes else "N/A"
        
        # Calculate weighted component scores
        price_change_score = W_PERCENT_CHANGE * std_price_change
        value_score = W_VALUE * std_value
        volume_trend_score = W_VOLUME_TREND * std_volume_trend
        
        results.append({
            "Name": item.get("id", "Unknown"),
            "Value": round(value, 2),
            "% Change": round(percent_change, 2),
            "Volume": round(volume, 2),
            "Vol Trend %": round(avg_trend, 2),
            "Daily Changes": daily_trend_str,
            "Price Score": round(price_change_score, 2),
            "Value Score": round(value_score, 2),
            "Trend Score": round(volume_trend_score, 2),
            "Total Score": round(score, 2)
        })

    df = pd.DataFrame(results)
    df_sorted = df.sort_values(by="Total Score", ascending=False)
    return df_sorted

class CurrencyAnalyzer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PoE Currency Investment Analyzer")
        self.setGeometry(100, 100, 800, 600)

        layout = QVBoxLayout()
        self.label = QLabel("Top Currency Investment Candidates")
        layout.addWidget(self.label)

        self.table = QTableWidget()
        layout.addWidget(self.table)

        self.refresh_button = QPushButton("Refresh Data")
        self.refresh_button.clicked.connect(self.load_data)
        layout.addWidget(self.refresh_button)

        self.setLayout(layout)
        self.load_data()

    def load_data(self):
        df = analyze_currency()
        self.table.setRowCount(len(df))
        self.table.setColumnCount(len(df.columns))
        self.table.setHorizontalHeaderLabels(df.columns)

        # Define columns that should be right-aligned (numeric columns)
        numeric_columns = ["Value", "% Change", "Volume", "Vol Trend %", 
                         "Price Score", "Vol Score", "Value Score", "Trend Score", "Total Score"]

        for row in range(len(df)):
            for col, key in enumerate(df.columns):
                item = QTableWidgetItem(str(df.iloc[row][key]))
                
                # Right align numeric columns
                if key in numeric_columns:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                
                # Color coding for certain columns
                if key == "Vol Trend %":
                    value = float(df.iloc[row][key])
                    if value > 0:
                        item.setForeground(QColor("green"))
                    elif value < 0:
                        item.setForeground(QColor("red"))
                
                self.table.setItem(row, col, item)

        # Adjust column sizes
        self.table.resizeColumnsToContents()
        
        # Set a minimum width for the Name column
        self.table.setColumnWidth(0, max(150, self.table.columnWidth(0)))
        
        # Make the table wider
        self.setMinimumWidth(1200)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CurrencyAnalyzer()
    window.show()
    sys.exit(app.exec_())
