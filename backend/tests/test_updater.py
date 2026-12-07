import subprocess as sp
from app import updater
def g(d,*a): sp.run(["git","-C",str(d),*a],check=True,capture_output=True)
def test_update_flow(tmp_path, monkeypatch):
    o=tmp_path/"o";c=tmp_path/"c";sp.run(["git","init","-q","-b","main",str(o)],check=True)
    for d in (o,): g(d,"config","user.email","a@b");g(d,"config","user.name","t")
    (o/"f").write_text("1");g(o,"add","f");g(o,"commit","-qm","1")
    sp.run(["git","clone","-q",str(o),str(c)],check=True)
    monkeypatch.setattr(updater,"REPO",str(c));monkeypatch.setattr(updater.os,"_exit",lambda n:None)
    assert updater.status()["behind"]==0
    (o/"f").write_text("2");g(o,"commit","-qam","2")
    s=updater.status();assert s["behind"]==1 and not s["dirty"]
    assert updater.apply()["updated"] and updater.status()["behind"]==0
