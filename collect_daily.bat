@echo off
rem Collect new Indian news articles from the newspaper RSS feeds (src\collect_indian.py).
rem Run once a day (Windows Task Scheduler) to grow data\raw\indian_news.csv; articles already
rem collected are skipped. The output of every run is appended to data\raw\collect_log.txt.
cd /d "%~dp0"
if not exist data\raw mkdir data\raw
set PYTHONIOENCODING=utf-8
echo ===== %date% %time% ===== >> data\raw\collect_log.txt
.venv\Scripts\python.exe -u -W ignore src\collect_indian.py --max 60 >> data\raw\collect_log.txt 2>&1
