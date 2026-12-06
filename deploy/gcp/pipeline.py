#!/usr/bin/env python3
"""Submit a durable operation to the app host over IAP and observe its bounded status."""
import json
import os
import subprocess
import time
from iap import connection
from contract import require


def ssh(channel, command, data=None):
    args=channel+[command]
    result=subprocess.run(args,input=data,capture_output=True,text=True,timeout=90)
    require(result.returncode == 0,'IAP command failed; operation may still be running')
    return json.loads(result.stdout)


def execute(channel, request):
    reply=ssh(channel,'sudo /usr/bin/python3 /opt/capstone-gcp/submit.py',json.dumps(request))
    require(reply['operationId'] == request['operationId'],'Unexpected operation')
    # Only operation IDs matching the strict grammar enter this fixed command.
    for attempt in range(120):
        reply=ssh(channel,'sudo /usr/bin/python3 /opt/capstone-gcp/status.py '+request['operationId'])
        if reply['status'] == 'done':
            with open(os.environ['GITHUB_OUTPUT'],'a') as output:
                output.write('operation_id='+request['operationId']+'\nrelease_id='+request['manifest']['releaseId']+'\n')
            return
        require(reply['status'] not in ['failed','rolled-back'],'Host failed; inspect/reconcile durable journal')
        time.sleep(10)
    raise RuntimeError('Observation timed out; host continues; retry identical operation')
