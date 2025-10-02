# ==========================================================
# Project 4 – Data Collection & Streamlit App
# Author: Ana J. Abreu Estevez
# Course: DTSX 3601-002
# Date: 2025-10-02
# Description:
#  Modal app to run the Streamlit dashboard for Alice Jules Coffee products.
#  Uses Supabase as the backend database.
#  Make sure to set SUPABASE_URL and SUPABASE_KEY as secrets in Modal.
#  Note: This file is named modal_app.py to avoid confusion with streamlit_app.py.
#  To run locally, use `streamlit run streamlit_modal.py`.
#  Deploy with `modal app deploy modal_app.py`.
#  Access the app at the URL provided by Modal after deployment.
# ==========================================================

import os
import shlex
import subprocess
from pathlib import Path
import modal

APP_NAME = "coffee-dashboard"       
STREAMLIT_ENTRYPOINT = "streamlit_modal.py"  
REMOTE_DIR = "/root/app"              

# ---- Build the image ----
image = (
    modal.Image.debian_slim(python_version="3.9")
    .pip_install(
        "streamlit==1.50.0",
        "pandas",
        "plotly",
        "python-dotenv",
        "supabase",
    )
    .add_local_dir(".", remote_path=REMOTE_DIR)  
)

app = modal.App(APP_NAME, image=image)

# ---- Web server ----
@app.function(
    secrets=[modal.Secret.from_name("CodingAssignment3")],   
)
@modal.web_server(8000)   
def run():
   
    target = f"{REMOTE_DIR}/{STREAMLIT_ENTRYPOINT}"
    target_q = shlex.quote(target)

    cmd = (
        f"streamlit run {target_q} "
        f"--server.port 8000 "
        f"--server.address 0.0.0.0 "
        f"--server.headless true "
        f"--server.enableCORS false "
        f"--server.enableXsrfProtection false "
        f"--browser.gatherUsageStats false"
    )

    env = os.environ.copy()

    
    subprocess.Popen(cmd, shell=True, env=env)
    print("Started Streamlit app with:", cmd)
    return "OK"