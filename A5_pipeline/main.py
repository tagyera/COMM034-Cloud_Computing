"""
COMM034 Coursework - Task A5: the ETL pipeline as an HTTP Cloud Run function.

Cloud Scheduler calls it every hour. The web app's "Run pipeline now" button
and `gcloud scheduler jobs run` start the same Scheduler job by hand. The
function is private: only callers with the Cloud Run Invoker role get in.

    POST /            copy new and changed documents
    POST /?full=true  copy everything and replace the table
"""

from datetime import datetime, timezone

import functions_framework

from etl import run_pipeline, trigger_type


@functions_framework.http
def etl(request):
    trigger = trigger_type(request.headers.get("X-CloudScheduler-ScheduleTime"),
                           datetime.now(timezone.utc))
    full = request.args.get("full", "").lower() == "true"
    try:
        return run_pipeline(trigger, full)
    except Exception as e:
        # An error status makes Cloud Scheduler try again.
        return {"status": "failed", "error": str(e)}, 500
