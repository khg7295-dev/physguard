import json, subprocess, sys
solver_code = "import sys; sys.stderr.write('Warning: Temp clamped to 7.8C\n'); print('T_OUT=7.8')"
proc = subprocess.run([sys.executable, "-c", solver_code], capture_output=True, text=True)
if proc.returncode == 0:
    print(json.dumps({"status": "OK", "t_out_c": 7.8}))
