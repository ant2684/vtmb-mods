# Owner-prepared save: one real finisher, without player/NPC staging.
import __main__,sys
LOG='__LOG__'
checks=0
home=None

def log(value):
    f=open(LOG,'a');f.write(repr(value)+'\n');f.close()

def command(name):setattr(__main__.ccmd,name,'')

def later(delay,expression):
    __main__.ScheduleTask(delay,"__import__('p5_probe').guard("+repr(expression)+")")

def guard(expression):
    try:eval(expression,globals())
    except:log(('ERROR',expression,str(sys.exc_info()[1])))

def native_state():
    try:
        f=open(LOG.replace('probe.log','gate.txt'),'r');s=f.read();f.close();return s
    except:return ''

def start():
    command('p5_female')
    later(.8,'start_ready()')

def start_ready():
    global home
    sys.stderr=open(LOG.replace('probe.log','python-errors.log'),'a',0)
    p=__main__.FindPlayer();home=p.GetOrigin()
    log(('OWNER_READY_SAVE',home,p.GetAngles(),p.GetModelName(),p.base_protean,p.active_protean))
    command('p5_camera')
    if not p.active_protean:command('p5_cast')
    later(.3,'ready()')

def ready():
    global checks
    checks=checks+1;p=__main__.FindPlayer()
    if not p.HasWeaponEquipped('item_w_claws'):
        if checks>40:raise RuntimeError('Protean did not equip claws')
        later(.1,'ready()');return
    if native_state().split('|')[0].lower().find('crouch')<0:
        if checks>40:raise RuntimeError('Crouch did not settle')
        command('p5_duck');later(.1,"command('p5_unduck')");later(.3,'ready()');return
    xyz=p.GetOrigin();log(('ATTACK_IN_PLACE',xyz,home))
    if ((xyz[0]-home[0])**2+(xyz[1]-home[1])**2+(xyz[2]-home[2])**2)>1:raise RuntimeError('Player moved before attack')
    command('p5_use');later(.13,"command('p5_unuse')")
    checks=0;later(.05,'wait_enter()')

def wait_enter():
    global checks
    checks=checks+1;s=native_state()
    if s.find('stealth_success_attacker')>=0:
        log(('STEALTH_ENTER',s));later(.1,'wait_end()');return
    if checks>60:raise RuntimeError('In-place sneak attack did not start: '+s)
    later(.05,'wait_enter()')

def wait_end():
    if native_state().endswith('|0xffffffff'):
        log(('STEALTH_RETURN',native_state()));later(1.,'finish()');return
    later(.1,'wait_end()')

def finish():
    log(('DONE',__main__.FindPlayer().GetOrigin()))
