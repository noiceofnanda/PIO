import klayout.db as k
from collections import Counter
d=k.LayoutVsSchematic()
d.read('final/deep-lvs.lvsdb')
x=d.xref()
pairs=list(x.each_circuit_pair())
print(k.__version__,len(pairs),Counter(str(p.status()) for p in pairs))
a=d.netlist().top_circuit()
b=d.reference.top_circuit()
print(a.name,b.name,a.pin_count(),b.pin_count())
assert len(pairs)==36 and all(str(p.status())=="Match" for p in pairs)
assert a.pin_count()==b.pin_count()==45
names=next(line.split()[2:] for line in open("final/schematic.cdl") if line.startswith(".SUBCKT tt_um_"))
source={n.upper():n for n in names}
assert len(source)==45
assert {a.net_for_pin(p.id()).name for p in a.each_pin()}==set(names)
for p in b.each_pin():
 r=b.net_for_pin(p.id())
 r.name=source[r.name]
for p in a.each_pin():
 n=a.net_for_pin(p.id())
 print(n.name,x.other_net_for(n).name)
 assert n.name==x.other_net_for(n).name
print([v for v in dir(d) if "log" in v])
ok=d.flag_missing_ports(a)
if not ok:
 for e in d.each_log_entry():print(str(e))
assert ok
print("PASS strict ports")
