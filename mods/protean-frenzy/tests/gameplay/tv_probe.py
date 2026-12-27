"""Deterministic TV actions, including a save during the first attack."""
import __main__
ROOT = '__ROOT__'


def log(value):
    f = open(ROOT+'/timeline.txt','a')
    f.write(repr(value)+'\n')
    f.close()


def attack(key):
    for i in (1, 2):
        actor = __main__.FindEntityByName('fighter_%i' % i)
        actor.SetAnimation(key)
    log(key)


def start():
    log('loaded')
    __main__.ScheduleTask(.5, "__import__('p5_probe').first()")


def first():
    attack('claws_attack_low')
    __main__.ScheduleTask(1., "__import__('p5_probe').second()")


def second():
    attack('claws_attack_medcombo')
    __main__.ScheduleTask(1., "__import__('p5_probe').finish()")


def finish():
    if __SAVE__:
        attack('claws_attack_low')
        __main__.ccmd.tvsave = ''
    log('DONE')
