"""
Google Sheets CRM Integration.

Uses gspread to log leads, bookings, and inquiries to a Google Sheet.
Fails gracefully if credentials are not provided.
"""

import gspread
from loguru import logger
from datetime import datetime

from app.config import get_settings


def _get_sheet(worksheet_name: str = "Bookings"):
    """
    Connect to Google Sheets and return a specific worksheet.
    Returns None if not configured or if connection fails.
    """
    settings = get_settings()
    if not settings.google_sheets_spreadsheet_id or not settings.google_sheets_credentials_file:
        return None
        
    try:
        # Connect using the service account credentials file
        gc = gspread.service_account(filename=settings.google_sheets_credentials_file)
        sh = gc.open_by_key(settings.google_sheets_spreadsheet_id)
        
        # Try to open the worksheet by name, fallback to first sheet
        try:
            return sh.worksheet(worksheet_name)
        except gspread.exceptions.WorksheetNotFound:
            # If named worksheet doesn't exist, use the default first sheet
            return sh.sheet1
            
    except Exception as e:
        logger.error(f"Failed to connect to Google Sheets CRM: {e}")
        return None


def log_booking(name: str, phone: str, date: str) -> bool:
    """
    Log a trial booking to the Google Sheets CRM.
    """
    sheet = _get_sheet("Bookings")
    if not sheet:
        logger.warning(f"CRM not configured. Skipped logging booking for {name} ({phone})")
        return False
        
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # Structure: [Timestamp, Name, Phone, Preferred Date, Status]
        sheet.append_row([timestamp, name, phone, date, "Pending"])
        logger.info(f"Successfully logged booking to CRM for {name}")
        return True
    except Exception as e:
        logger.error(f"Failed to log booking to CRM: {e}")
        return False
