"""Generate portable interactive HTML from a run's own summary and chart data."""
import base64
import json
from pathlib import Path

def create_dashboard(output):
    root=Path(__file__).resolve().parent
    template=(root/"dashboard_template.html").read_text(encoding="utf-8")
    summary=json.loads((output/"summary.json").read_text(encoding="utf-8"))
    summary["config"]=json.loads((output/"run_config.json").read_text(encoding="utf-8"))
    html=template.replace("__SUMMARY__",json.dumps(summary,ensure_ascii=False).replace("</","<\\/"))
    for token,filename in [("__SENSITIVITY__","sensitivity.png"),("__DISPATCH__","storage_dispatch.png")]:
        data=base64.b64encode((output/filename).read_bytes()).decode("ascii")
        html=html.replace(token,"data:image/png;base64,"+data)
    (output/"dashboard.html").write_text(html,encoding="utf-8")

if __name__=="__main__":
    create_dashboard(Path(__file__).resolve().parent/"results")
