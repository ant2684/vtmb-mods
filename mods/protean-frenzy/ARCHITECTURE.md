# Native boundaries

The runtime exposes only loaded_vampire and loaded_client. Startup INI parsing
enables eight scoped implementations; Inventory readiness controls only its
dependent transform and custom melee features. Matching model-pool isolation
has its own signature/ownership guards and does not depend on those options.

The collector preserves the original order and weights of retained animations.
The local player uses custom combos in normal combat. NPCs and the player
during Frenzy use stock moves. The shared models retain nine original names
in their existing slots so scripted scenes can address them directly.
The collector passes unrelated activity lists through unchanged.

The client positions the blood effect using the victim's animated Spine2
bone. The two shared models dispatch the effect for each animation pair.
The game supplies the maps and NPC models.

Native event/task ownership replaces the old mod Python support. Effects and
inventory remain bound to validated actors/serials; stale queued exits cannot
outlive their owning scene. Legitimate direct commands remain available outside
owned scenes. The game still runs its own original scripts.

The main server module registers finisher particles during map precaching.
The transformation camera restores the selected view after the human
return finishes.

Hook groups verify supported bytes before transaction, restore original page
protection and instruction visibility, and retain reachable helper storage if
rollback cannot safely detach it. Production has no diagnostic plugin or logging.
Game/resource inputs remain external to this source tree.
