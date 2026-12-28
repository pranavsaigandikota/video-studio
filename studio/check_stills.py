"""Makes the portraits and opening frames for a script without the slower video step."""
import json, sys, time
from pathlib import Path
import scene
script = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
j = scene.SceneJob(sys.argv[2], script); j.work.mkdir(parents=True, exist_ok=True); stop = lambda: False
t = time.time(); p = {n: j._portrait(i, c, stop) for i, (n, c) in enumerate(j.cast.items())}
print("portraits", round(time.time() - t), "s"); t = time.time()
for k in range(j.count): j._still(k, p, stop)
print(j.count, "stills", round(time.time() - t), "s")
