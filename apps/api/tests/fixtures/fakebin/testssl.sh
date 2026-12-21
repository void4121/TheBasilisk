#!/usr/bin/env python3
import json, sys
a = sys.argv[1:]
out = a[a.index("--jsonfile") + 1]
rows = [
  {"id": "heartbleed", "severity": "HIGH", "finding": "VULNERABLE (NOT ok)", "cve": "CVE-2014-0160", "cwe": "CWE-119"},
  {"id": "cipher_order", "severity": "MEDIUM", "finding": "server does not honor cipher order", "cve": "", "cwe": ""},
  {"id": "secure_renego", "severity": "LOW", "finding": "minor nit", "cve": "", "cwe": ""},
  {"id": "overall", "severity": "OK", "finding": "fine", "cve": "", "cwe": ""},
]
json.dump(rows, open(out, "w"))
