"""Test the shipped ZIP after relocating it into a path with spaces and CJK."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import zipfile

TEST = """
import sys, tempfile, zipfile, io
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from distill import Store
from community.resources import skill_pack, NAMES
from community import kits, field
from distill.media import capabilities
assert capabilities()["local_only"]
from desktop_entry import prepare_demo
with tempfile.TemporaryDirectory() as temp:
    workspace=Path(temp)
    demo=workspace / '演示'
    prepare_demo(demo)
    s=Store(demo)
    assert (Path(s.export_task(1)['path'])/'SOP.md').is_file()
    assert len(s.list_sources()) == 4
    store=Store(workspace / "test")
    assert field.instantiate(store)["status"]=="WAITING_REVIEW"
    rows=kits.catalog()
    assert len(rows)==10 and {row["track"] for row in rows}=={"general"}
    app=Path(sys.argv[1])
    assert len(list((app/"community/kits").glob("*.json")))==len(rows)
    assert {p.name for p in (app/"skills").iterdir()}==set(NAMES)
    for item in rows:
        assert kits.instantiate(store,item['id'])["status"]=="WAITING_REVIEW"
    assert len(store.list_tasks())==len(rows)+1
    with zipfile.ZipFile(io.BytesIO(skill_pack())) as z:
        assert z.testzip() is None and len(z.namelist())==2*len(NAMES)+2
    for name in NAMES:
        with zipfile.ZipFile(io.BytesIO(skill_pack(name))) as z:
            assert z.testzip() is None and name+"/SKILL.md" in z.namelist() and len(z.namelist())==4
    if (Path(sys.argv[1]) / 'pypdf').exists():
        from pypdf import PdfWriter
        from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
        writer=PdfWriter()
        page=writer.add_blank_page(320,240)
        font=DictionaryObject({NameObject(k):NameObject(v) for k,v in
              [('/Type','/Font'),('/Subtype','/Type1'),('/BaseFont','/Helvetica')]})
        page[NameObject('/Resources')]=DictionaryObject({
            NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        stream=DecodedStreamObject()
        stream.set_data(b'BT /F1 14 Tf 12 110 Td (Verify the release file) Tj ET')
        page[NameObject('/Contents')]=stream
        pdf=workspace/'sample.pdf'
        writer.write(str(pdf))
        entry=store.import_file(pdf)
        assert 'Verify the release file' in entry['segments'][0]['text'],entry
        print('PASS: text PDF extracted')
    print(f"PASS: {len(rows)+1} review tasks, demo exports, {len(NAMES)} individual skills + full Skill ZIP")
"""

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    archive=p.parse_args().archive.resolve()
    with zipfile.ZipFile(archive) as z:
        for member in z.namelist():
            data = z.read(member)
            if str(Path.home()).encode() in data or b"/var/folders/" in data:
                raise ValueError(f"Private build path in {member}")
    with tempfile.TemporaryDirectory(prefix="DistillDesk 试运行 ") as d:
        root = Path(d)
        subprocess.run(["ditto","-x","-k",archive,root],check=True)
        app=root/"DistillDesk.app"
        resources=app/"Contents/Resources"
        runtime=resources/"python"
        assert (runtime/"lib/python3.12/LICENSE.txt").is_file()
        if (resources/"app/pypdf").is_dir():
            assert (resources/"app/pypdf/LICENSE").is_file()
        if (runtime/"BUILD").read_text().strip()=="20260414" and "arm64" in archive.name:
            notices=Path(__file__).resolve().parent/"licenses"
            assert (notices/"LICENSE.openssl-3.txt").is_file()
            for notice in notices.glob("*.txt"):
                assert (runtime/"licenses"/notice.name).read_bytes()==notice.read_bytes()
        library=runtime/"lib/libpython3.12.dylib"
        assert subprocess.check_output(["otool", "-D", library], text=True).splitlines()[-1]=="@rpath/"+library.name
        subprocess.run(["codesign","--verify","--deep","--strict","--verbose=2",app],check=True)
        subprocess.run([resources/"python/bin/python3","-I","-S","-B","-c",TEST,
                        resources/"app"],cwd=root,check=True)
        for extras in ([],["--demo"]):
            subprocess.run([app/"Contents/MacOS/DistillDesk","--smoke-test",*extras],
                           cwd=root,check=True,timeout=55)
        subprocess.run(["codesign","--verify","--deep","--strict","--verbose=2",app],check=True)
