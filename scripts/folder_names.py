"""Pure approved-name planner: creates no folders and performs no network operations."""
from datetime import date, timedelta
import json
import sys
MONTHS = ('January February March April May June July August September October November December').split()
DAYS = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
def folder_names(day):
    monday = day - timedelta(days=day.weekday())
    sunday = monday + timedelta(days=6)
    return [str(monday.year), f'{monday.month:02d} - {MONTHS[monday.month-1]} {monday.year}',
            f'{monday:%d-%m-%Y} to {sunday:%d-%m-%Y}', f'{DAYS[day.weekday()]} {day:%d-%m-%Y}']
if __name__ == '__main__':
    print(json.dumps(folder_names(date.fromisoformat(sys.argv[1])), indent=2))
