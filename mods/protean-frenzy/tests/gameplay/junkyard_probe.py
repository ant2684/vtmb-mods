"""Temporary Python 2.1 timeline for the first Junkyard car."""
import __main__, sys
ROOT = '__ROOT__'
def log(value):
    f = open(ROOT+'/timeline.txt','a')
    f.write(repr(value)+'\n')
    f.close()
def later(t, call):
    __main__.ScheduleTask(t, "__import__('p5_probe')."+call)
def start():
    log(('loaded', __main__.FindPlayer().GetOrigin()))
    later(.5, 'turn()')
def turn():
    __main__.ccmd.jyturn = ''
    later(1., 'stop()')
def stop():
    __main__.ccmd.jystop = ''
    later(.5, 'cross()')
def cross():
    p = __main__.FindPlayer()
    p.SetOrigin((-248.,2214.,-110.))
    log(('cross',p.GetOrigin()))
    later(.01,'watch(0)')
def watch(j):
    if j == 0 and __SIDE__:
        __main__.FindPlayer().SetOrigin((88.,2218.,-110.))
    npc = __main__.FindEntityByName('first_killer')
    car = __main__.FindEntityByName('first_car')
    if npc and car:
        log((j,npc.sequence,npc.GetOrigin(),car.GetOrigin(),__main__.FindPlayer().GetOrigin()))
    if j < 33 and __SHOTS__:
        __main__.ccmd.screenshot = ''
    if j < 60:
        later(.04,'watch('+str(j+1)+')')
    else:
        log('done')
