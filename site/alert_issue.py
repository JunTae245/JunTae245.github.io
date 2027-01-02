"""(본문에 저장소 주인을 불러서 '참여' 알림 = 기본 설정에서 메일로 감)
alert.json (strong.notify 가 남김) → GitHub 이슈. 저장소 주인에게 GitHub 메일·앱 알림이 감."""
import json, os, subprocess, sys
p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "alert.json")
if os.path.exists(p):
    for a in json.load(open(p, encoding="utf-8")):
        subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/issues", "-f", "title=" + a["title"], "-f", "body=" + a["body"] + "\n\n@JunTae245"], check=False)
    os.remove(p)
