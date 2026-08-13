import re
from typing import Optional
from datetime import datetime


class DataParser:
    FIELD_LABELS = [
        'full name', 'phone number', 'email', 'company name', 'website',
        "what's your company's turnover", 'turnover', 'what type of bussiness',
        'bussiness', 'methods of lead generation', 'what methods',
        'pick a time', 'pick a time that works best'
    ]

    def __init__(self):
        pass

    def parse(self, text: str) -> dict:
        lines = self._join_continuation_lines(text)

        result = {
            "methods": self._extract_methods(lines),
            "company_name": self._extract_company_name(lines),
            "website": self._extract_website(lines),
            "linkedin": "",
            "turnover": self._extract_turnover(lines),
            "meeting_time": self._extract_meeting_time(lines),
            "business_model": self._extract_business_model(lines),
            "email": self._extract_email(lines),
            "name": self._extract_name(lines),
            "number": self._extract_phone(lines),
        }

        for key in result:
            if result[key]:
                result[key] = self._clean_value(result[key])

        return result

    def _join_continuation_lines(self, text: str) -> str:
        raw_lines = text.split('\n')
        joined = []
        current = ""

        for line in raw_lines:
            line = line.strip()
            if not line:
                continue
            if self._is_field_start(line):
                if current:
                    joined.append(current)
                current = line
            else:
                current = current + " " + line if current else line

        if current:
            joined.append(current)

        return "\n".join(joined)

    def _is_field_start(self, line: str) -> bool:
        lower = line.lower()
        for label in self.FIELD_LABELS:
            if lower.startswith(label):
                return True
        return False

    def _get_field_value(self, lines: str, field_patterns: list) -> str:
        for pattern in field_patterns:
            match = re.search(pattern, lines, re.IGNORECASE | re.DOTALL)
            if match:
                return match.group(1).strip()
        return ""

    def _extract_methods(self, lines: str) -> str:
        patterns = [
            r'(?:methods|what methods).*?lead generation.*?:\s*(.*?)(?=\n|$)',
            r'lead generation.*?:\s*(.*?)(?=\n|$)',
        ]
        return self._get_field_value(lines, patterns)

    def _extract_company_name(self, lines: str) -> str:
        patterns = [
            r'company name:\s*(.*?)(?=\n|$)',
        ]
        return self._get_field_value(lines, patterns)

    def _extract_website(self, lines: str) -> str:
        patterns = [
            r'website:\s*(.*?)(?=\n|$)',
        ]
        raw = self._get_field_value(lines, patterns)
        if not raw:
            return ""
        website = raw.strip()
        website = re.sub(r'\s+', '', website)
        lower = website.lower()
        if lower.startswith('www') and not lower.startswith('www.'):
            website = 'www.' + website[3:]
        if not website.startswith('http'):
            website = 'https://' + website
        domain = website.split('//')[-1]
        parts = domain.split('.')
        if len(parts) == 2:
            name, tld = parts
            valid_tlds = ['com', 'in', 'org', 'net', 'co', 'io']
            if tld.lower() not in valid_tlds:
                if tld.lower().endswith('com'):
                    website = website[:-len(tld)] + tld[:-3] + '.com'
                else:
                    website = website + '.com'
        return website

    def _extract_turnover(self, lines: str) -> str:
        patterns = [
            r"turnover.*?:\s*(.*?)(?=\n|$)",
        ]
        raw = self._get_field_value(lines, patterns)
        if not raw:
            return ""
        turnover = raw.strip()
        turnover = re.sub(r'₹\s*', '', turnover)
        turnover = re.sub(r'(\d+CR)\s+(\d+CR)', r'₹\1 - ₹\2', turnover)
        turnover = re.sub(r'(\d+CR)\s*-\s*(\d+CR)', r'₹\1 - ₹\2', turnover)
        turnover = re.sub(r'₹\s*₹', '₹', turnover)
        if not turnover.startswith('₹') and 'CR' in turnover.upper():
            turnover = '₹' + turnover.lstrip('₹ ')
        return turnover

    def _extract_meeting_time(self, lines: str) -> str:
        patterns = [
            r'(\d{4}-\d{2}-\d{2}T\d{2}[.:]\d{2}[.:]\d{2}[+-]\d{4})',
            r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})',
            r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})',
            r'(\d{4}-\d{2}-\d{2})',
            r'(\d{2}[/-]\d{2}[/-]\d{4})',
            r'(\d{2}[/-]\d{2}[/-]\d{2})',
            r'((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s*\d{4}\s+at\s+\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)\s*(?:IST)?)',
            r'((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s*\d{4})',
            r'(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})',
            r'(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm))',
            r'(\d{1,2}\s*(?:AM|PM|am|pm))',
        ]

        for pattern in patterns:
            match = re.search(pattern, lines, re.IGNORECASE)
            if match:
                time_str = match.group(1)
                time_str = time_str.replace('.', ':')
                return self._format_meeting_time(time_str)
        return ""

    def _format_meeting_time(self, time_str: str) -> str:
        formats = [
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M",
            "%Y-%m-%d",
            "%d/%m/%Y",
            "%d-%m-%Y",
            "%d/%m/%y",
            "%d-%m-%y",
            "%I:%M %p",
            "%I:%M%p",
            "%I %p",
            "%I%p",
            "%b %d, %Y",
            "%B %d, %Y",
            "%d %b %Y",
            "%d %B %Y",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(time_str, fmt)
                if dt.year < 100:
                    dt = dt.replace(year=dt.year + 2000)
                return dt.strftime("%Y-%m-%d %I:%M %p")
            except ValueError:
                continue

        return time_str

    def _extract_business_model(self, lines: str) -> str:
        patterns = [
            r'bussiness.*?run.*?:\s*(.*?)(?=\n|$)',
        ]
        return self._get_field_value(lines, patterns)

    def _extract_email(self, lines: str) -> str:
        patterns = [
            r'email:\s*([\w.+-]+@[\w-]+\.[\w.]+)',
            r'([\w.+-]+@[\w-]+\.[\w.]+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, lines, re.IGNORECASE)
            if match:
                email = match.group(1).strip()
                if '.' not in email.split('@')[1]:
                    next_part = lines[match.end():match.end()+10].strip()
                    if next_part.startswith('.in') or next_part.startswith('.com'):
                        email = email + next_part.split()[0]
                    elif next_part.startswith('in'):
                        email = email + '.in'
                    elif next_part.startswith('com'):
                        email = email + '.com'
                return email
        return ""

    def _extract_name(self, lines: str) -> str:
        patterns = [
            r'full name:\s*(.*?)(?=\n|$)',
        ]
        for pattern in patterns:
            match = re.search(pattern, lines, re.IGNORECASE)
            if match:
                name = match.group(1).strip()
                name = re.sub(r'\s+', ' ', name)
                if len(name) > 1 and len(name) < 50:
                    return name
        return ""

    def _extract_phone(self, lines: str) -> str:
        match = re.search(r'(\+91\d{10})', lines)
        if match:
            phone = match.group(1)
            if len(phone) == 13:
                return phone
        match = re.search(r'(\d{10})', lines)
        if match:
            return '+91' + match.group(1)
        return ""

    def _clean_value(self, value: str) -> str:
        value = re.sub(r'\s+', ' ', value)
        value = value.strip(' .,;:')
        if value.endswith('...') or value.endswith('..'):
            value = value[:-2].strip()
        return value
