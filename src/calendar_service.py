import os
import uuid
import json
from pathlib import Path
from datetime import datetime, timedelta
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


SCOPES = ["https://www.googleapis.com/auth/calendar.events"]

BASE_DIR = Path(__file__).parent.parent
CREDENTIALS_PATH = BASE_DIR / "credentials.json"
TOKEN_PATH = BASE_DIR / "token.json"


class CalendarService:
    def __init__(self, credentials_path: str = None, token_path: str = None,
                 timezone: str = "Asia/Kolkata"):
        self.credentials_path = Path(credentials_path) if credentials_path else CREDENTIALS_PATH
        self.token_path = Path(token_path) if token_path else TOKEN_PATH
        self.timezone = timezone
        self.service = None
        self._authenticate()

    def _authenticate(self):
        creds = None
        if self.token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not self.credentials_path.exists():
                    raise FileNotFoundError(
                        f"credentials.json not found at {self.credentials_path}. "
                        "Download it from Google Cloud Console."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.credentials_path), SCOPES
                )
                creds = flow.run_local_server(port=0)
            with open(self.token_path, "w") as f:
                f.write(creds.to_json())
        self.service = build("calendar", "v3", credentials=creds)

    def is_connected(self) -> bool:
        try:
            self.service.events().list(
                calendarId="primary", maxResults=1
            ).execute()
            return True
        except Exception:
            return False

    def create_event(self, summary: str, start_dt: datetime, duration_minutes: int = 30,
                     description: str = "", attendees: list = None,
                     location: str = "") -> dict:
        end_dt = start_dt + timedelta(minutes=duration_minutes)
        event = {
            "summary": summary,
            "start": {"dateTime": start_dt.isoformat(), "timeZone": self.timezone},
            "end": {"dateTime": end_dt.isoformat(), "timeZone": self.timezone},
            "conferenceData": {
                "createRequest": {
                    "requestId": str(uuid.uuid4()),
                    "conferenceSolutionKey": {"type": "hangoutsMeet"}
                }
            },
            "reminders": {"useDefault": True},
        }
        if description:
            event["description"] = description
        if attendees:
            event["attendees"] = [{"email": e} for e in attendees]
        if location:
            event["location"] = location

        result = self.service.events().insert(
            calendarId="primary",
            body=event,
            conferenceDataVersion=1,
            sendUpdates="all" if attendees else "none",
        ).execute()

        meet_link = ""
        for ep in result.get("conferenceData", {}).get("entryPoints", []):
            if ep.get("entryPointType") == "video":
                meet_link = ep["uri"]
                break

        return {
            "id": result["id"],
            "meet_link": meet_link,
            "html_link": result.get("htmlLink", ""),
            "status": result.get("status", ""),
        }

    def update_event(self, event_id: str, summary: str = None, start_dt: datetime = None,
                     duration_minutes: int = None, description: str = None,
                     attendees: list = None) -> dict:
        event = self.service.events().get(
            calendarId="primary", eventId=event_id
        ).execute()

        if summary:
            event["summary"] = summary
        if start_dt:
            event["start"] = {"dateTime": start_dt.isoformat(), "timeZone": self.timezone}
            end_dt = start_dt + timedelta(minutes=duration_minutes or event.get("duration_minutes", 30))
            event["end"] = {"dateTime": end_dt.isoformat(), "timeZone": self.timezone}
        if description is not None:
            event["description"] = description
        if attendees is not None:
            event["attendees"] = [{"email": e} for e in attendees]

        result = self.service.events().update(
            calendarId="primary",
            eventId=event_id,
            body=event,
            sendUpdates="all" if attendees else "none",
        ).execute()

        meet_link = ""
        for ep in result.get("conferenceData", {}).get("entryPoints", []):
            if ep.get("entryPointType") == "video":
                meet_link = ep["uri"]
                break

        return {
            "id": result["id"],
            "meet_link": meet_link,
            "html_link": result.get("htmlLink", ""),
            "status": result.get("status", ""),
        }

    def delete_event(self, event_id: str, send_notifications: bool = True) -> bool:
        self.service.events().delete(
            calendarId="primary",
            eventId=event_id,
            sendUpdates="all" if send_notifications else "none",
        ).execute()
        return True

    def get_upcoming_events(self, hours: int = 24) -> list:
        now = datetime.utcnow().isoformat() + "Z"
        future = (datetime.utcnow() + timedelta(hours=hours)).isoformat() + "Z"
        result = self.service.events().list(
            calendarId="primary",
            timeMin=now,
            timeMax=future,
            singleEvents=True,
            orderBy="startTime",
        ).execute()
        return result.get("items", [])

    def get_event(self, event_id: str) -> dict:
        return self.service.events().get(
            calendarId="primary", eventId=event_id
        ).execute()


if __name__ == "__main__":
    print("Testing Google Calendar connection...")
    cal = CalendarService()
    if cal.is_connected():
        print("Connected to Google Calendar!")
        events = cal.get_upcoming_events(hours=24)
        print(f"Upcoming events in next 24h: {len(events)}")
    else:
        print("Failed to connect.")
