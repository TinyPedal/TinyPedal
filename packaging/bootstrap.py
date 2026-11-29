import os
import sys

runtime = os.path.dirname(sys.executable)
source = runtime
os.chdir(source)
os.environ["APPDATA"] = os.path.join(runtime, "profile")
os.makedirs(os.environ["APPDATA"], exist_ok=True)
sys.path[:0] = [source, os.path.join(source, "thirdparty")]
__path__ = [os.path.join(source, "tinypedal")]
__file__ = os.path.join(__path__[0], "__init__.py")
with open(__file__, "rb") as source_file:
    exec(compile(source_file.read(), __file__, "exec"))