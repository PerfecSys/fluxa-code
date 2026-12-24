"""scripts/publish_public_release.sh: what it takes and refuses, with a gh of the test's own that
answers from two folders and writes down what it was asked to publish."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the job runs on Linux")

SCRIPT = Path(__file__).parent.parent / "scripts" / "publish_public_release.sh"
BUILT = ["FluxaCode-Setup.exe", "FluxaCode-Setup-1.2.3.exe", "fluxa-code-linux.tar.gz", "install.sh"]
GH = '''#!/usr/bin/env python3
import json, os, pathlib, shutil, sys
here, args = pathlib.Path(os.environ["FAKE"]), sys.argv[1:]
said = json.loads((here / "said.json").read_text())
public = "PerfecSys/PerfecSys_FC_Releases" in " ".join(args)
assert os.environ["GH_TOKEN"] == ("writes-there" if public else "reads-here"), args
if args[:2] == ["release", "view"]:
    print(said["body"] if "body" in args else str(said["draft"]).lower())
elif args[:2] == ["release", "download"]:
    shutil.copytree(here / "files", args[args.index("--dir") + 1], dirs_exist_ok=True)
elif args[:2] == ["attestation", "verify"]:
    assert args[args.index("--source-ref") + 1] == "refs/tags/v1.2.3"
    sys.exit(pathlib.Path(args[2]).name in said["unattested"])
elif args[0] == "api":
    print("\\n".join(said["there"]))
    sys.exit(said["down"])
elif args[:2] == ["release", "create"]:
    (here / "published.json").write_text(json.dumps(args))
else:
    sys.exit("unknown: " + " ".join(args))
'''


@pytest.fixture
def release(tmp_path):
    repo, fake = tmp_path / "repo", tmp_path / "fake"
    (repo / "scripts").mkdir(parents=True)
    (fake / "files").mkdir(parents=True)
    shutil.copy(SCRIPT, repo / "scripts")
    (repo / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n')
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "gh").write_text(GH)
    (tmp_path / "bin" / "gh").chmod(0o755)
    for name in BUILT:
        (fake / "files" / name).write_text(name)
    (fake / "files" / "SHA256SUMS.txt").write_text(
        "".join(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n" for name in BUILT))

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True, capture_output=True)

    def run(tag="v1.2.3", there=("FluxaCode",), draft=False, unattested=(), down=0, token="writes-there"):
        (fake / "said.json").write_text(json.dumps(
            {"there": list(there), "draft": draft, "unattested": list(unattested), "down": down, "body": "The notes"}))
        done = subprocess.run(
            ["bash", "scripts/publish_public_release.sh", tag], cwd=repo, capture_output=True, text=True, timeout=30,
            env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "FAKE": str(fake),
                 "GH_TOKEN": "reads-here", "PUBLIC_TOKEN": token})
        published = fake / "published.json"
        return done.returncode, done.stdout + done.stderr, json.loads(published.read_text()) if published.exists() else None

    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-qm", "1.2.3")
    git("tag", "-a", "v1.2.3", "-m", "1.2.3")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    run.git, run.files = git, fake / "files"
    return run


def test_the_same_files_go_to_the_public_repository(release):
    code, said, published = release()
    assert code == 0, said
    assert published[2] == "FluxaCode-v1.2.3" and "--latest=true" in published
    assert [Path(p).name for p in published[-5:]] == [*BUILT, "SHA256SUMS.txt"]


def test_an_older_line_doesnt_become_the_latest(release):
    assert "--latest=false" in release(there=["FluxaCode-v1.10.0", "FluxaCode-v1.2.2"])[2]
    assert "--latest=true" in release(there=["FluxaCode-v1.2.2", "FluxaCode-v0.9.0"])[2]


@pytest.mark.parametrize("how, why", [
    ({"there": ["FluxaCode-v1.2.3"]}, "never replaced"),
    ({"down": 1}, "doesn't answer"),
    ({"draft": True}, "a draft or a pre-release"),
    ({"unattested": ["install.sh"]}, "no attestation"),
    ({"tag": "v1.2.3-rc1"}, "not a stable version"),
    ({"tag": "v1.2.4"}, "doesn't match pyproject"),
    ({"token": ""}, "FC_RELEASES_TOKEN is missing"),
])
def test_refused(release, how, why):
    code, said, published = release(**how)
    assert code and why in said and published is None, said


def test_a_file_changed_missing_or_added_is_refused(release):
    installer = release.files / "FluxaCode-Setup.exe"
    installer.write_text("another")
    assert "is not the one in SHA256SUMS" in release()[1]
    installer.unlink()
    assert "exactly the files" in release()[1]
    installer.write_text("FluxaCode-Setup.exe")
    (release.files / "extra.exe").write_text("x")
    code, said, published = release()
    assert code and "exactly the files" in said and published is None


def test_a_tag_that_isnt_on_main_is_refused(release):
    release.git("checkout", "-q", "--orphan", "other")
    release.git("commit", "-qm", "not main's")
    release.git("tag", "-f", "v1.2.3")
    code, said, published = release()
    assert code and "not a commit of main" in said and published is None
