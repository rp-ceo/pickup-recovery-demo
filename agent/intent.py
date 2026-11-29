"""Task-limited local intent recognition. Curated examples, no network or keys."""
import math
import re
from collections import Counter

from choices import ADDRESS_OK
from messages import SPANISH, plain_spanish
from parcel_identity import parcel_issue
from service_questions import asks_price, service_question


EXAMPLES = {
    "pickup": [
        "The courier never came to collect my return",
        "My return pickup failed can I book another collection",
        "I waited at home all afternoon and nobody came",
        "My pickup window ended is the driver still coming",
        "The collection was missed my parcel is still here",
        "Will the courier be able to find my pickup address",
        "Could you help reschedule my collection",
        "The courier missed my pickup",
        "Pickup failed",
        "My parcel was never collected",
        "The courier never took the box",
        "The driver didn't show up",
    ],
    "other": [
        "Where is my refund my money has not reached my bank",
        "Where is my returned parcel on the way to the warehouse",
        "Can I exchange the shoes for a different size",
        "My order never arrived",
        "My delivery hasn't arrived",
    ],
}
WORDS = re.compile(r"[a-z]+")
STOP = set("a an the all my you has is at can i to for be in it of am me how and was are on help please".split())
FINANCIAL = re.compile(r"\b(compensat\w*|reimburs\w*|refund|waiv\w*|voucher|store credit|"
                       r"pay me|charged|money back|double charge)\b", re.I)
PICKUP_PRICING = re.compile(r"\b(?:fees?|costs?|how much(?! (?:longer|time))|who (?:pays|covers)|(?:pay|paid) for|"
                            r"(?:a|any|another|extra|additional) charge|charge (?:me|my card)|"
                            r"(?:have|need) to pay|(?:is|will) [^?!.]{0,32}\bfree(?! to))\b", re.I)
CONDITIONAL_FEE = re.compile(
    r"\b(?:if|assuming|provided|as long as)\b[^.!?;]{0,40}\b(?:no (?:charge|fee)|free of charge)\b", re.I)
REFUND_STATUS = re.compile(
    r"\b(?:where(?:'s| is) (?:my |the )?refund|when (?:will|can|should) (?:i|we) "
    r"(?:get|receive|expect) (?:my |our |the |a )?refund|refund (?:status|hasn.t arrived|not received))\b", re.I)
PARCEL = r"(?:it|(?:the|my|our) (?:parcel|return|package|box))"
COURIER = r"(?:driver|courier)"
DROP_POINT = r"(?:drop[- ]?off(?: point)?|parcel (?:shop|locker)|post office|depot|locker|pickup point)"
DROP_POINT_ES = r"(?:punto de (?:entrega|recogida|devolucion)|(?:oficina de )?correos|taquilla)"
SHOP_STAFF = r"(?:shop assistant|(?:shop |store |counter )?clerk|shopkeeper)"
HANDOVER_ES = (r"(?:se (?:lo|la|los|las) (?:di|dimos|entregue|entregamos)|"
               r"(?:(?:le )?(?:di|dio|dimos|dieron)|entregue|entrego|entregamos) (?:el paquete|la caja)) "
               r"(?:al |a la |a un |a una )(?:dependient[ea]|encargad[oa]|emplead[oa]|"
               r"mensajer[oa]|carter[oa]|transportista|conductor(?:a)?|repartidor(?:a)?)")
COMPLETED_COLLECTION = (
    r"(?:was|got|has been) (?:already |finally )?(?:collected|picked up|dropped off)",
    rf"(?:dropped|handed) {PARCEL} (?:off|in) (?:at|to) "
    rf"(?:the |a |my )?{DROP_POINT}",
    rf"(?:handed|gave|passed) {PARCEL} (?:over )?to (?:our |my |the |a )?(?:carrier|postal worker|{COURIER}|{SHOP_STAFF})",
    rf"(?:sent|posted|mailed|shipped) {PARCEL} (?:back|by (?:post|mail)|to (?:the )?(?:seller|store|shop))",
    rf"(?:left|put|placed|deposited|dropped off) {PARCEL} (?:at|in|with) (?:a |the |our |my )?{DROP_POINT}",
    rf"(?:dropped|checked) {PARCEL} (?:off|in) (?:at|with|in) (?:a |the |our |my )?{DROP_POINT}",
    rf"(?:took|taken|brought|delivered) {PARCEL} (?:back )?to (?:the |a )?{DROP_POINT}",
    rf"(?:already|finally) (?:collected|picked (?:{PARCEL} )?up)",
    rf"{COURIER} (?:did come|came|stopped by) and (?:collect(?:ed)? {PARCEL}|pick(?:ed)? {PARCEL} up)",
    rf"{COURIER} (?:came and |has |had )?(?:just |already |finally )?"
    rf"(?:(?:collected|picked up|took|has taken) {PARCEL}|picked {PARCEL} up)",
    rf"(?:someone|somebody|they) (?:else |already |just )?(?:collected {PARCEL}|picked {PARCEL} up)",
    rf"{COURIER} (?:now |already )?has {PARCEL}",
    rf"and (?:now |already )?(?:has|took|collected|picked up) {PARCEL}",
    rf"and (?:just |finally )?picked {PARCEL} up",
    rf"(?:he|she|they|you)(?:'ve|'s| have| has)? (?:just |already )?(?:took|taken|collected|picked up) {PARCEL}",
    rf"{PARCEL} (?:went|left|is|was) (?:already |now )?with (?:the|our|your|a) {COURIER}",
    rf"(?:handed|gave) {PARCEL} (?:in|over)",
    rf"(?:i|we)(?:'ve| have)? (?:already )?(?:posted|mailed|returned) {PARCEL}",
    rf"(?:i|we)(?:'ve| have)? (?:already )?(?:taken|took|brought|dropped off|left|handed in) {PARCEL} "
    rf"(?:at|to|with) (?:the |a |my )?(?:{DROP_POINT}|{SHOP_STAFF})",
    rf"{PARCEL}(?: is|'s) (?:already |now )?(?:at|in) (?:the |a |my )?{DROP_POINT}",
    rf"(?:i|we) (?:already )?dropped {PARCEL} off",
    rf"(?:handed|gave) {PARCEL} (?:over )?to (?:the|your|a) (?:{COURIER}|{SHOP_STAFF})",
    rf"(?:handed|gave) (?:him|her|them) {PARCEL}",
)
ALREADY_COLLECTED = re.compile(r"\b(?:" + "|".join(COMPLETED_COLLECTION) + r")\b", re.I)
COLLECTION_QUESTION = re.compile(
    rf"\b(?:did (?:the |my )?{COURIER} (?:collect|pick)|was {PARCEL} (?:collected|picked up)|"
    rf"(?:has|have) (?:the |my )?{COURIER} (?:collected|picked))\b", re.I)
SCAN_QUESTION = re.compile(
    rf"(?:did (?:the {COURIER}|they) (?:actually |already )?(?:take|collect|pick up) {PARCEL}|"
    rf"(?:was|has) {PARCEL} (?:been )?(?:collected|picked up))"
    r"(?: or is it (?:only|just) booked)?\??", re.I)
REPORTED_SCAN = re.compile(r"\b(?:tracking|(?:the |my )?(?:app|tracking page|carrier record)) "
                           r"(?:says|shows|lists|marks)\b[^.!?]{0,65}\b(?:collected|picked up)\b", re.I)


REPORTED_ABSENCE = re.compile(
    r"\b(?:driver|courier|carrier|tracking)\b[^.!?]{0,48}\b(?:said|says|reported|marked|wrote|shows)\b"
    r"[^.!?]{0,32}\b(?:unavailable|absent|away|was out|wasn't (?:home|there)|was not (?:home|there))\b")
AT_HOME = re.compile(r"\b(?:i|we) (?:was|were|stayed|worked|waited) (?:at home|from home|home|inside|in all (?:day|morning|afternoon))\b")


def disputes_absence(message):
    text = plain_spanish(message).replace("’", "'")
    return bool(REPORTED_ABSENCE.search(text) and AT_HOME.search(text))


def asks_scan(message):
    return bool(SCAN_QUESTION.fullmatch(message.lower().strip(" .!?")))


DOUBTS_COLLECTION = re.compile(
    r"\b(?:don't think|do not think|not sure|can't confirm|cannot confirm|doubt|if|whether|"
    r"is it possible|no se si|no estoy segur[oa]|y si)\b[^.!?;]{0,48}$", re.I)
NEGATED_HANDOVER = re.compile(r"\b(?:not|never|nobody|no one|no|nunca|tampoco|haven't|hasn't|hadn't|didn't|don't|will|might|could|should|to) (?:already |actually |really )?$", re.I)
VISIT = r"(?:pickups?|collections?|drivers?|couriers?|visits?)"
DECLINED_VISIT = (
    r"(?:no longer want|do not want|don't want) to return (?:it|this|the item)",
    r"(?:nothing (?:left )?to (?:return|collect|pick ?up)|no longer have (?:anything to return|it|"
    r"(?:the|my) (?:parcel|package|box|item)))",
    r"cancel (?:my |the |this )?(?:pickup|collection|return|courier|driver)",
    r"(?:never|didn't|did not) (?:ask for|request(?:ed)?|book(?:ed)?) (?:a |the |this )?(?:pickup|collection)",
    r"(?:do not|don't|don't want to|do not want to|stop) (?:schedule|arrange|book|rebook|reschedule)",
    r"(?:don't (?:want|need)|do not (?:want|need)|no need for|no longer (?:need|want)) "
    rf"(?:another |a new |a second |a |the |this |any more )?{VISIT}",
    rf"(?:no (?:more|further)|no repeat) {VISIT}",
    r"(?:do not|don't|no need to) send (?:anyone|somebody|someone) (?:again|else)",
    rf"(?:do not|don't) send (?:a |the |another |second |new )*{COURIER}",
    r"(?:(?:i(?:'ll| will| can| would rather|'d rather) |let me )drop|dropping|dropped) "
    r"(?:it|the parcel|my return) off myself",
)
NO_REBOOK = re.compile(r"\b(?:" + "|".join(DECLINED_VISIT) + r")\b", re.I)
HUMAN_REQUEST = re.compile(
    r"\b(?:speak|talk|chat|connect|transfer|put me through)(?: me)? (?:with |to )?"
    r"(?:(?:a|an|your|the|real|live|human|customer|support|service) )*"
    r"(?:human|person|agent|representative|operator|advisor|support)\b|"
    r"\b(?:want|need|get me|ask for|let me speak to) (?:a |an |to talk to |to speak to |real |live |human |support )*"
    r"(?:person|human|agent|representative|operator)\b|"
    r"\b(?:someone|somebody|a person|a representative|an agent|your team)"
    r"(?: (?:from|on|in) (?:your |the )?(?:support )?team)? (?:please )?"
    r"(?:call|ring|contact|phone|email|message) me\b", re.I,
)
CANCEL_REQUEST = re.compile(
    r"\b(?:i (?:want|need|would like) to cancel|i'd like to cancel|(?:please|can you|could you) cancel)\b|"
    r"\b(?:call off|scrap) (?:[^.!?;]{0,35} )?(?:pickup|collection|visit|booking|appointment)\b|"
    r"\b(?:keeping (?:the|my|this) (?:item|order|purchase)|changed my mind about returning)\b|"
    r"\b(?:pickup|collection|courier) (?:is |is now )?no longer (?:needed|required|wanted)\b|"
    r"^(?:please )?cancel(?: (?:it|this|that|the booking|the appointment))?[.! ]*$", re.I,
)
COURIER_ON_WAY = re.compile(
    r"\b(?:(?:courier|driver|van|truck|he|she|they)(?:'s|'re| is| are| was)|"
    r"(?:courier|driver|dispatch|they|she|he)(?: just)? (?:said|says|told me|called|texted|messaged))\s+"
    r"[^.!?]{0,60}?\b(?:on (?:my|his|her|their|the) way|heading (?:here|over|to (?:me|my address))|"
    r"(?:still )?coming|will (?:still )?(?:come|arrive|be here)|running late|outside|at (?:my|the) door|in (?:my|the|our) driveway|"
    r"(?:\d+|a few|five|ten|fifteen|twenty|thirty) (?:min(?:ute)?s?|hours?) (?:away|out))\b", re.I,
)
DRIVER_ARRIVAL_ES = re.compile(
    r"\b(?:esta|sigue|viene|llega|llegara) (?:de camino|en camino|en la puerta|"
    r"(?:a|en) (?:\d+|unos|pocos|cinco|diez|quince|veinte) minutos?)\b")
UNCERTAIN_ARRIVAL = re.compile(r"\b(?:if|whether|not sure|don't know|no se|si|no estoy segur[oa])\b")
SELF_QUESTION = re.compile(r"\b(?:(?:can|could|may|should|must|do|am|are) (?:we|i)|puedo|podemos|debo|deberia|tengo que)\b")


def reports_arrival(text):
    for part in re.findall(r"[^.,!?¿;\n]+[.,!?;]?", text):
        arrival = COURIER_ON_WAY.search(part) or DRIVER_ARRIVAL_ES.search(part)
        if not arrival or UNCERTAIN_ARRIVAL.search(part[:arrival.start()]):
            continue
        if not part.endswith("?") or SELF_QUESTION.search(part[arrival.end():]):
            return True
    return False


VISIT_QUESTIONS = {"visit_status", "unattended_pickup"}
LEAVE_PARCEL = re.compile(r"\b(?:leave|put|dejar) (?:it|them|(?:the|my|our|el|la|mi) "
                         r"(?:box|parcel|package|return|paquete|caja))\b|\b(?:dejarlo|dejarla)\b|"
                         r"\b(?:take|collect|pick up) .{0,28}?from (?:my |the )?(?:porch|doorstep|concierge|reception)\b")
WAIT_AT_HOME = (r"keep waiting|wait(?:ing)? (?:in|around|at home|for (?:the |my )?(?:driver|courier))|"
                r"(?:stay|be|remain) (?:at home|home|indoors|here)|stay in|(?:stick|hang) around")
LEAVE_HOME = (r"(?:can|may) (?:i|we) (?:go|leave)(?: now| yet)?(?=[?!.]|$)|"
              r"(?:pop|nip|step|head|go|duck) out|(?:pop|nip) to|free to (?:go|leave)|leave (?:now|yet|the house|my (?:home|place))")
DRIVER_STATUS = (r"(?:driver|courier|anyone|anybody|someone|they) (?:is |are )?(?:still |actually )?(?:coming|due|on (?:the|their) way)|"
                 r"where(?:'s| is) (?:the|my|your) (?:driver|courier)")
VISIT_STATUS_ES = (r"(?:puedo|podemos) (?:ya )?(?:salir|ir(?:me|nos)?)|quedarme|seguir esperando|esperar (?:en casa|al repartidor)|"
                   r"si salgo|(?:esta|sigue|viene) (?:todavia |aun )?(?:de |en )?camino|"
                   r"(?:va a venir|viene) (?:alguien|el (?:mensajero|repartidor))|(?:mensajero|repartidor) va a pasar")
WAIT_FOR_VISIT = re.compile(rf"\b(?:{WAIT_AT_HOME}|{LEAVE_HOME}|{DRIVER_STATUS}|{VISIT_STATUS_ES})\b")

VISIT_AT_ADDRESS = re.compile(r"\b(?:anyone|someone|the (?:driver|courier)) (?:still )?(?:due|coming) (?:at|to) this address\b")


ADDRESS_CHANGE = re.compile(
    r"\b(?:use|collect (?:it |the (?:parcel|box) )?from|come to) (?:my |our |the )?"
    r"(?:office|workplace|home|flat|building|shop|house)(?: address)? instead\b|"
    r"\b(?:wrong|incorrect|different|old|outdated|new|incomplete) (?:pickup |collection |street )?address\b|"
    r"\b(?:address|postcode|zip code|flat number|apartment number)\b[^;.!?]{0,36}\b"
    r"(?:wrong|incorrect|outdated|missing|incomplete|has changed|isn't mine|is not mine)\b|"
    r"\b(?:change|correct|fix|amend|update|switch) (?:my |the |our |that |this )?(?:pickup |collection )?"
    r"(?:address|location)\b|"
    r"\b(?:different|new|another) (?:pickup |collection )(?:location|place)\b|"
    r"\b(?:collect|pickup|pick) (?:it|(?:the|my|our) (?:package|parcel|return|box)) (?:up )?from "
    r"(?:(?:a different|another|a new) (?:location|place|address)|[^.!?;]{1,42}\binstead)\b|"
    r"\b(?:i(?:'ve| have)?|we(?:'ve| have)?) (?:just |recently )?(?:moved|changed (?:my|our) address)\b", re.I,
)
NEGATED_CANCEL = re.compile(r"\b(?:don't|do not|never) (?:want (?:you )?to )?(?:cancel|call off)\b", re.I)
DECLINED_COMPENSATION = re.compile(
    r"\b(?:no (?:compensation|reimbursement) (?:is )?(?:needed|necessary|requested)|"
    r"(?:don't|do not) (?:want|need) (?:any )?(?:compensation|reimbursement))\b", re.I,
)
DATED_NO_SHOW = re.compile(
    r"\bno (?:courier|driver) (?:on |again )?(today|yesterday|this morning|this afternoon|last night|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)
MISSED = (r"(?:missed|failed|never (?:came|arrived|showed up|turned up)|"
          r"(?:nobody|no one) (?:came|showed up|turned up|has shown up|has come)|"
          r"(?:did not|didn['’]?t|has not|hasn['’]?t) (?:come|show(?:ed|n)?(?: up)?|turn(?:ed)? up|arriv(?:e|ed)))")
MULTIPLE = r"(?:both|two|three|four|five|several|multiple|[2-9]|[1-9]\d+)"
REPEAT_VISIT = r"(?:second|third|fourth|fifth|[2-9](?:nd|rd|th)|[1-9]\d+(?:st|nd|rd|th))"
VISIT_NOUN = r"(?:pickups?|collections?|visits?|appointments?|attempts?)"
VISIT_DAY = r"(?:yesterday|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
REPEAT_COUNT = (
    rf"{MISSED} (?:on )?{VISIT_DAY} (?:or|and) (?:on )?{VISIT_DAY}",
    rf"{MISSED} (?:on )?(?:either|both) (?:days?|times?|occasions?|visits?|attempts?)",
    rf"(?:both|each) (?:times|days|occasions) (?:i|we) (?:waited|stayed) "
    rf"[^.!?]{{0,40}}?{MISSED}",
    rf"{MISSED}\b[^.!?;]{{0,45}}?\b(?:twice|again|{MULTIPLE} times|{REPEAT_VISIT} (?:pickup|collection|attempt))",
    rf"{MISSED}\b[^.!?;]{{0,45}}[.!?;]\s*(?:this|that|it)(?: is| was|'s) the {REPEAT_VISIT} time",
    rf"(?:pickup|collection|pick up)\b[^.!?;]{{0,35}}\btwice\s+and\s+{MISSED}",
    rf"(?:{REPEAT_VISIT} time|again)[, ]+[^.!?;]{{0,45}}?\b{MISSED}",
    rf"(?:{MULTIPLE}|{REPEAT_VISIT}|another) (?:courier |driver |pickup |collection )?no[- ]shows?",
    rf"no[- ]show (?:twice|again)|missed (?:{MULTIPLE}|(?:both|all) (?:of )?(?:the|my|our)) {VISIT_NOUN}",
    rf"(?:{MULTIPLE}|{REPEAT_VISIT}) (?:failed|missed) {VISIT_NOUN}",
    rf"{MULTIPLE} (?:pickup |collection )?{VISIT_NOUN} (?:have |were )?(?:failed|missed)",
    rf"(?:{REPEAT_VISIT}|another) (?:pickup|collection) (?:has |was )?(?:failed|missed)",
    rf"(?:{MULTIPLE} days? (?:in a row|running)|(?:stayed|waited) (?:at )?home twice)"
    rf"[^.!?;]{{0,55}}?{MISSED}",
    rf"{MISSED}[^.!?;]{{0,50}}?\b{MULTIPLE} days? (?:in a row|running)",
    rf"(?:two|both|2) {VISIT_NOUN}\b[^.?!;]{{0,40}}?\b{MISSED} (?:for|to) (?:either|both)",
    rf"(?:(?:that|this|it)(?:'s| is| was) )?(?:twice now|the second time)[,.:!?;\s]+"
    rf"(?:the |my |our )?(?:courier |driver |pickup |collection )?(?:has |was )?{MISSED}",
)
REPEAT = re.compile(r"\b(?:" + "|".join(REPEAT_COUNT) + r")\b", re.I)
PICKUP_CONTEXT = re.compile(
    r"\b(pickup|pick up|courier|driver|collect\w*|nobody came|no one came|waited at home)\b", re.I)


QUALIFIED_MISS = re.compile(
    rf"\b{MISSED}\b|\b(?:never|not|wasn't|hasn't been|weren't) (?:collected|picked up|taken)\b|"
    r"\b(?:rebook|reschedule|another pickup|another collection|new pickup|still coming|still here|"
    r"window (?:has )?ended|find my pickup address|nobody (?:came|turned up)|never took)\b", re.I)
PARTIAL_COLLECTION = re.compile(
    r"\b(?:(?:collected|picked up|took) (?:only |just )?(?:one|some) of (?:them|the (?:parcels|packages|boxes))|"
    r"(?:only|just) (?:picked up|took|collected) one (?:parcel|package|box|return)|"
    r"(?:picked up|took|collected) (?:only |just )?(?:the first|one) (?:parcel|package|box|return) "
    r"(?:but|and) (?:left|the other|the second)|"
    r"(?:handed|gave) (?:the (?:courier|driver) )?the (?:first|second) (?:one|parcel|box|package)|"
    r"(?:entregue|di) (?:al (?:mensajero|repartidor) )?el (?:primer|segundo) (?:paquete|bulto)|"
    r"(?:vino (?:por|a (?:recoger|buscar))|se llevo|recogio|retiro) (?:solo |solamente )?"
    r"un[oa] de (?:l[oa]s|mis|nuestr[oa]s) (?:(?:dos|tres|cuatro|\d+) )?(?:cajas|paquetes|bultos)|"
    r"(?:solo|solamente) (?:se llevo|recogio) un[oa])\b", re.I)

ES_OBJECT = r"(?:(?:el|mi|nuestro|este) (?:paquete|bulto|envio)|(?:la|mi|nuestra|esta) (?:caja|devolucion))"
ES_TRANSFER = (r"(?:(?:he|has|ha|hemos|han) (?:dejado|llevado|entregado|enviado|depositado|mandado)|"
               r"deje|dejo|dejamos|lleve|llevo|llevamos|entregue|entrego|entregamos|envie|envio|deposite|mando)")
ES_DESTINATION = rf"(?:en |a |al |por |con )(?:un |una |el |la )?(?:{DROP_POINT_ES}|mensajero|repartidor|transportista|conductor(?:a)?|tienda)"
ES_HANDOVER = (rf"(?:lo |la ){ES_TRANSFER} (?:ya |ayer )?{ES_DESTINATION}|"
               rf"(?:lo |la )(?:he |ha |han |hemos )?entregado\b|"
               rf"{ES_TRANSFER} {ES_OBJECT} (?:ya |ayer )?{ES_DESTINATION}")

SPANISH_INTENTS = (
    ("human", r"\b(?:agente|persona|hablar con|llamadme)\b"),
    ("money", r"\b(?:cobrar|cobraron|cobrado|cobro|coste|cargo|compensacion|pagar|dinero)\b"),
    ("refund_status", r"\breembolso\b"),
    ("cancel", r"\b(?:cancelar|cancela|no quiero (?:otra|la) recogida|"
               r"no (?:quiero|necesito) (?:devolver(?:lo|la)?|que (?:lo |la )?recojan)|"
               r"me (?:lo|la) quedo|no hace falta que vengan)\b"),
    ("address_change", r"\b(?:otra direccion|otro (?:domicilio|lugar)|me (?:he mudado|mude)|"
                       r"(?:cambiar|corregir|cambie|cambiado) (?:de |la |mi |el )?(?:direccion|domicilio)|"
                       r"(?:direccion|domicilio) (?:ha cambiado|(?:es |esta )?(?:mal|distint[oa]|antigu[oa]|incorrect[oa]|equivocad[oa]))|"
                       r"(?:direccion|domicilio) (?:nuev[oa]|de recogida es)|(?:nuev[oa]) (?:direccion|domicilio))\b"),
    ("repeat_miss", r"\b(?:dos veces|otra vez|segunda vez|tercera vez|dos dias (?:seguidos|consecutivos)|"
                    r"(?:ni )?ayer (?:ni|y) hoy|(?:ni )?hoy (?:ni|y) ayer|"
                    r"ninguna de las dos (?:citas|visitas|recogidas)|"
                    r"(?:en )?las dos ocasiones[^.!?]{0,45}(?:nadie vino|no vino))\b"),
    ("already_collected", rf"\b(?:{ES_HANDOVER}|{HANDOVER_ES}|(?:lo |la )?(?:entregue|deje) (?:el paquete |la caja )?"
                          r"(?:al (?:mensajero|repartidor)|en (?:un|el) (?:punto|locker|buzon)|en correos)|"
                          rf"(?:lo |la )?(?:lleve|entregue|deje) (?:el paquete |la caja )?"
                          rf"(?:al |a |en (?:un |el |la )?){DROP_POINT_ES}|"
                          rf"(?:el paquete|la caja) (?:ya )?esta en (?:un |el |la )?{DROP_POINT_ES}|"
                          r"(?:se (?:lo|la) (?:han llevado|llevaron)|ya (?:lo|la) han recogido)|"
                          r"ya (?:se )?(?:lo )?(?:recogieron|recogio|llevo)|"
                          r"(?:mensajero|repartidor) (?:se lo llevo|recogio el paquete))\b"),
    ("pickup", r"\b(?:nadie (?:vino|ha venido)|no (?:ha |han )?"
               r"(?:venido|llegado|vino|vinieron|llego|recogieron|lo recogio|lo han recogido))\b"),
)
FRUSTRATED = re.compile(
    r"\b(?:ridiculous|frustrat(?:ed|ing)|furious|took (?:a|the) day off|lost a day of work)\b", re.I)


CLAUSE_BREAK = re.compile(r"[.!?;,\n]+|\b(?:but|however|except|although|since then|afterwards|"
                          r"and|because|since|after|as|when|so|pero|aunque|porque|asi que|sin embargo|"
                          r"desde entonces|despues|al final|y)\b")
REPORTED_MISS = re.compile(
    rf"\b(?:{MISSED}|never collected|(?:wasn't|was not|not) collected|nadie (?:vino|ha venido)|"
    r"no (?:vino|llego|ha venido|lo recogieron|pasaron a recoger)|recogida (?:fallida|fallo))\b")
PARCEL_STILL_HERE = re.compile(
    r"(?:i've|we've|i have|we have) (?:still )?got (?:it|(?:the|my|our) (?:parcel|package|box|return))|"
    r"(?:i|we) still have (?:it|(?:the|my|our) (?:parcel|package|box|return))|"
    r"(?:it|(?:the|my|our) (?:parcel|package|packaging|box|return))(?: is|'s) still (?:here|at home|with me|with us)|"
    r"(?:i|we) (?:never|haven't|have not) handed (?:it|the parcel|the package) over|"
    r"(?:aun|todavia|sigo) (?:tengo|teniendo) (?:el paquete|la caja)|"
    r"(?:el paquete|la caja) (?:sigue|esta) (?:aqui|conmigo)")
CUSTODY_DETAIL = re.compile(
    r"\b(?:parcel|package|box|bag|label|locker|post office|driver has|courier has|"
    r"it(?:'s| is) (?:already |now )?(?:with|at|in)|handed|shipped|dropped|"
    r"paquete|bulto|caja|taquilla|correos|envie|entregue|lleve|deje)\b")
STILL_WITH_SHOPPER = re.compile(
    rf"(?:{PARCEL}(?: is not| isn't|'s not) (?:at|in) (?:the |a )?{DROP_POINT}|"
    rf"(?:i|we) (?:haven't|have not|didn't|did not|never) (?:take|taken|bring|brought|leave|left) {PARCEL}"
    rf" (?:to|at|in|with) (?:the |a )?(?:{DROP_POINT}|{SHOP_STAFF})|"
    rf"(?:yo )?(?:no|nunca|tampoco) {HANDOVER_ES}|"
    rf"(?:el paquete|la caja) no esta en (?:un |el |la )?{DROP_POINT_ES}|"
    rf"(?:yo )?no (?:lo |la )?(?:lleve|entregue|deje) (?:el paquete |la caja )?"
    rf"(?:al |a |en (?:un |el |la )?){DROP_POINT_ES})"
    r"(?: yet| now| todavia| aun)?")
PICKUP_FOLLOWUP = re.compile(
    r"(?:can|could|would) (?:you|i|we) (?:please )?(?:"
    r"(?:book|arrange|schedule|get|request) (?:a new|a replacement|another) (?:pickup|collection|visit)|"
    r"(?:rebook|reschedule)(?: (?:it|(?:the|my) (?:pickup|collection)))?|"
    r"check(?: (?:it|the (?:times|available times|pickup)|for me))?)|"
    r"(?:please )?(?:rebook|reschedule)(?: (?:it|(?:the|my) (?:pickup|collection)))?|"
    r"(?:i|we) (?:don't|do not) want to miss another (?:pickup|collection)|"
    r"what (?:should|can) (?:i|we) do(?: now| next)?|what (?:happens|now)(?: next)?|"
    r"(?:is|was) (?:the )?(?:courier|driver) still coming|"
    r"(?:puedes|podemos|puedo) (?:concertar|reservar|programar) (?:otra|una nueva) recogida|"
    r"(?:gracias|thanks|thank you|please|por favor)")


def sentiment_only(text):
    if not FRUSTRATED.search(text):
        return False
    rest = FRUSTRATED.sub("", text.casefold())
    return bool(re.fullmatch(r"(?:[\s,.!]|this is|i'm|i am|i |for this|work|off)*", rest))


HELP_REQUEST = re.compile(
    r"(?:(?:please |por favor )?(?:(?:can|could|would) (?:someone|you) (?:please )?)?"
    r"(?:help|assist)(?: (?:us|me))?(?: with (?:this|it))?(?: please)?|"
    r"would you mind (?:helping|assisting)(?: (?:us|me))?(?: with (?:this|it))?|"
    r"(?:can|could|would) (?:you|someone) (?:please )?(?:give|lend) (?:us|me) a hand|"
    r"(?:i|we)(?: would|.d) (?:appreciate|welcome) (?:some |any |your )?(?:help|assistance)(?: with (?:this|it))?|"
    r"(?:what (?:do|should|can) (?:i|we) do|how (?:do|can) (?:i|we) (?:proceed|get help))(?: next| now)?|"
    r"(?:me |nos )?(?:echais|echas|echarias) una mano|"
    r"(?:(?:me|nos) )?(?:puedes|podrias|podeis|podriais|podrian|pueden) (?:ayudar(?:me|nos)?|echar(?:me|nos) una mano)|"
    r"(?:que (?:hago|hacemos|debo hacer|puedo hacer)(?: ahora)?|ayuda(?:me|nos)?|por favor))")
MISSED_VISIT = re.compile(r"\b(?:pickup|collection|recogida) (?:didn't|did not|never) "
                          r"(?:happen|take place)|\b(?:no se (?:hizo|realizo)|no tuvo lugar) la recogida\b")
DECLINE_POST = re.compile(
    r"\b(?:i|we) (?:don't|do not|would rather not|no longer want to|don't want to|do not want to) "
    r"(?:return|send|ship|mail|post)(?: (?:it|this|them|the [\w-]+))? (?:back )?(?:by|via|through) (?:the )?(?:post|mail|post office)\b|"
    r"\b(?:no (?:quiero|queremos|voy a|vamos a)) (?:devolver|enviar|mandar)(?:lo|la|los|las)?(?: (?:esto|el paquete|la caja))? por correo(?:s)?\b")
WITHDRAW_RETURN = re.compile(
    r"\b(?:(?:i|we) (?:won't|will not|am not|are not|no longer (?:plan|want) to|do not want to|don't want to) "
    r"(?:be )?return(?:ing)? (?:it|this|the \w+)|(?:ya no (?:voy|vamos) a|no voy a|ya no quiero) devolver(?:lo|la)|me lo quedo|"
    r"(?:(?:i've|i have|we have) decided to|i'll|we'll|i will|we will) keep (?:it|the (?:item|order|purchase))|"
    r"(?:ya )?no (?:lo|la) (?:voy|vamos) a devolver)\b")
PARCEL_LOSS = re.compile(
    r"\b(?:parcel|package|box|item|it|paquete|caja|articulo)\b (?:itself )?"
    r"(?:(?:is|was|got|went|has been|has gone|fue|esta|se ha|ha sido) )?(?:completely |totally )?(?:destroyed|stolen|lost|"
    r"missing(?! (?:a|the|its) )|desaparecio|extraviad[oa]|burned|burnt|thrown away|perdid[oa]|robad[oa]|destruid[oa])\b|"
    rf"\b(?:threw|thrown|tossed) {PARCEL} (?:away|out)\b|"
    r"\b(?:lost|misplaced|threw away|discarded|stole|destroyed|perdi|tir[eé]|robaron) "
    r"(?:it|(?:the|my|our|el|la|mi) (?:parcel|box|package|item|paquete|caja))\b")
PARCEL_REPORT = re.compile(
    rf"\b{PARCEL} (?:was|has been|went|got|is no longer|is now) \w+|"
    rf"\b(?:i've|we've|i have|we have) (?:already )?\w+(?:ed|en|wn) {PARCEL}\b|"
    r"\b(?:el paquete|la caja|mi paquete) (?:fue|ha sido|ya no esta|se ha|se quedo)\b")


TRANSFER_ACTION = re.compile(r"\b(?:dejado|depositado|entregado|enviado|llevado|entregaron|recibio|"
                             r"handed|gave|dropped|posted|mailed|shipped|handing|mailing|delivered)\b")


OTHER_HOLDER = re.compile(
    rf"\b(?:[\w'-]+ (?:already |now |still )?(?:has|holds|kept) {PARCEL}|"
    rf"(?:left|placed) {PARCEL} with (?:my|the|our|a) (?:concierge|neighbou?r|doorman|receptionist)|"
    rf"(?:lo|la) (?:tiene|tienen|guarda|guardan) (?:el |la |mi |un |una )?(?:tienda|transportista|vecin[oa]|"
    r"mensajero|repartidor|carter[oa]|ellos|ellas)|(?:el paquete|la caja) (?:esta|sigue|se quedo) con (?:el|la|mi|un|una) )")
CUSTODY_WORDS = re.compile(r"\b(?:box|parcel|package|paquete|caja|bulto|correos|post office|locker|taquilla)\b")
NEGATED_TRANSFER = re.compile(r"\b(?:haven't|have not|hasn't|has not|never|nobody(?:'s| has)?|no one(?:'s| has)?) "
                              r"(?:yet )?(?:handed|collected|shipped|sent|dropped|taken|picked)\b")


def unclear_custody(message):
    text = plain_spanish(message).replace("’", "'")
    if OTHER_HOLDER.search(text):
        return True
    if CUSTODY_WORDS.search(text) and re.search(r"\b(?:no se si|no estoy segur[oa]|not sure|unsure)\b", text):
        return True
    for part in CLAUSE_BREAK.split(text):
        if NEGATED_TRANSFER.search(part):
            continue
        if any(DOUBTS_COLLECTION.search(part[:event.start()]) for event in ALREADY_COLLECTED.finditer(part)):
            return True
        if PARCEL_REPORT.search(part) and not (PARCEL_STILL_HERE.fullmatch(part.strip()) or
                                              STILL_WITH_SHOPPER.fullmatch(part.strip()) or REPORTED_MISS.search(part)):
            return True
        if TRANSFER_ACTION.search(part) and re.search(
                rf"\b(?:{ES_OBJECT}|{PARCEL}|correos|locker|post office)\b", part):
            if not re.search(r"\b(?:no|nunca|never|haven't|not)\b", part):
                return True
    return False


CONFIRM_RETURN = re.compile(
    r"(?:yes|si|(?:yes |si )?(?:i|we) (?:still )?have (?:it|the (?:parcel|box|package))"
    r" and (?:i |we )?(?:still )?want (?:it collected|(?:a |the )?pickup|to return it)|"
    r"(?:si |yes )?(?:aun |todavia )?tengo el paquete y quiero (?:devolverlo|que lo recojan)|"
    r"(?:yes )?(?:i|we) found (?:it|the parcel) and (?:still )?want (?:it collected|to return it))")


def unverified_update(text):
    parts = [part.strip(" :¿¡-") for part in CLAUSE_BREAK.split(plain_spanish(text))]
    reports = [bool(REPORTED_MISS.search(part) or MISSED_VISIT.search(part)) for part in parts]
    if not any(reports):
        return False
    first_miss = reports.index(True)
    for index, part in enumerate(parts):
        if not part or reports[index]:
            continue
        if PARCEL_STILL_HERE.fullmatch(part) or STILL_WITH_SHOPPER.fullmatch(part):
            continue
        if PICKUP_FOLLOWUP.fullmatch(part) or HELP_REQUEST.fullmatch(part) or sentiment_only(part):
            continue
        if index > first_miss or CUSTODY_DETAIL.search(part):
            return True
    return False


def spanish_intent(text):
    text = plain_spanish(text)
    text = re.sub(r"\b(?:no (?:quiero |hay que )?cancelar|no canceles|no quiero quedarmelo)\b", "", text)
    if re.search(r"\b(?:no se si|no estoy segur[oa]|puedes (?:comprobar|ver) si)\b", text):
        return "unknown"
    visit_text = re.sub(
        r"\b(?:(?:llame|escribi|pregunte|comprobe|introduje la direccion) (?:dos|tres) veces|"
        r"(?:segunda|tercera) vez que (?:(?:te|les|os) )?(?:escribo|llamo|pregunto))\b", "", text)
    for label, pattern in SPANISH_INTENTS:
        source = visit_text if label == "repeat_miss" else text
        for event in re.finditer(pattern, source):
            if label == "already_collected" and re.search(r"\b(?:no|nunca|tampoco)\s*$", text[:event.start()]):
                continue
            return label
    return None


CUSTODY_REPORT = re.compile(
    r"\b(?:parcel|package|box|return|it)(?: is|'s| was) (?:(?:already|now|still) )?(?:with|at|in)\b|"
    r"\b(?:they|someone|carrier|courier|driver|shop|office|store|clerk) (?:already |now |still )?"
    r"(?:has|have|took|accepted) (?:it|the|my|our|this)\b|"
    r"\b(?:took|brought|returned|taking|bringing) (?:it|this|that|the parcel|my return) "
    r"(?:back|to|into)\b|\ben manos (?:de|del)\b")
CHANGED_VISIT = re.compile(
    r"\b(?:address|postcode|(?:wrong|different|old|new) (?:building|entrance|flat|location)|"
    r"fee|charge|refund|cancel|hold off|stop|wait a minute|no collection needed|changed my mind|"
    r"(?:do not|don't) (?:send|come)|no (?:one|courier|driver) needs? to come|"
    r"direccion|cobro|cancelar|adresse|adreca|annul\w*|anul\w*|frais|tarif|depos\w*|"
    r"deixat|lliurat|entregat|remis|remise|relais|ramass\w*|recollit|canviat|demena\w*|"
    r"handed|dropped|shipped|collected|picked up|recogid[oa]s? ya|never happened|plans (?:have )?changed|"
    r"can.t be (?:home|there)|won.t be (?:home|there)|(?:something|what) (?:else |just |has )*"
    r"(?:happened|changed)|second label)\b")


def booking_concern(message):
    text = plain_spanish(message).replace("\u2019", "'")
    text = VISIT_AT_ADDRESS.sub("driver due here", text)
    if COLLECTION_QUESTION.search(text) or any(DOUBTS_COLLECTION.search(text[:match.start()])
                                               for match in ALREADY_COLLECTED.finditer(text)):
        return True
    return any(not ADDRESS_OK.fullmatch(part.strip()) and (CUSTODY_REPORT.search(part) or CHANGED_VISIT.search(part))
               and not PARCEL_STILL_HERE.fullmatch(part.strip())
               and not (PARCEL_STILL_HERE.search(text) and NEGATED_TRANSFER.search(part))
               for part in CLAUSE_BREAK.split(text))


def visit_question(text):
    if "?" in text or "¿" in text or SELF_QUESTION.search(text):
        if LEAVE_PARCEL.search(text):
            return "unattended_pickup"
        if WAIT_FOR_VISIT.search(text):
            return "visit_status"
    return None


def explicit_intent(text):
    text = re.sub(r"\bpick[- ]up\b", "pickup", text, flags=re.I).replace("\u2019", "'")
    normalized = plain_spanish(text)
    identity = parcel_issue(normalized)
    if identity:
        return identity
    if PARCEL_LOSS.search(normalized):
        return "parcel_unavailable"
    postal = DECLINE_POST.search(normalized)
    if postal:
        rest = normalized[:postal.start()] + normalized[postal.end():]
        other = explicit_intent(rest) if rest.strip(" .?!¿¡") else None
        return other if other not in {None, "pickup", "unknown", "visit_status"} else "home_pickup"
    if WITHDRAW_RETURN.search(normalized):
        return "withdraw_return"
    partial = PARTIAL_COLLECTION.search(normalized)
    if partial:
        prefix = text[:partial.start()]
        if DOUBTS_COLLECTION.search(prefix):
            return "unknown"
        if not NEGATED_HANDOVER.search(prefix):
            return "partial_collection"
    spanish = spanish_intent(text) if SPANISH.search(text) else None
    if spanish not in {None, "pickup"}:
        if spanish == "money" and asks_price(text):
            return "pickup_price"
        return spanish
    if HUMAN_REQUEST.search(text):
        return "human"
    cancel_text = NEGATED_CANCEL.sub("", text)
    if NO_REBOOK.search(cancel_text) or CANCEL_REQUEST.search(cancel_text):
        return "cancel"
    if ADDRESS_CHANGE.search(text):
        return "address_change"
    if COLLECTION_QUESTION.search(text):
        return "unknown"
    for collection in ALREADY_COLLECTED.finditer(text):
        prefix = text[:collection.start()]
        if DOUBTS_COLLECTION.search(prefix):
            return "unknown"
        if not NEGATED_HANDOVER.search(prefix):
            return "already_collected"
    if re.search(r"\b(?:no longer have (?:the (?:box|parcel|package)|it)|(?:ya )?no (?:lo|la) (?:tengo|tenemos)|(?:ya )?no (?:tengo|tenemos) (?:el paquete|la caja)|(?:el paquete|la caja) ya no est[aá] conmigo)\b", normalized):
        return "parcel_unavailable"
    if PARCEL_STILL_HERE.search(normalized) and re.search(r"\b(?:wait(?:ed|ing)?|watch(?:ed|ing)?|esperando)\b", normalized):
        return "pickup"
    if reports_arrival(normalized):
        return "courier_en_route"
    if REFUND_STATUS.search(text) and not PICKUP_PRICING.search(text):
        return "refund_status"
    money_text = DECLINED_COMPENSATION.sub("", text)
    if asks_price(money_text):
        return "pickup_price"
    service = service_question(text)
    if service and not FINANCIAL.search(money_text):
        return service
    pickup_fee = PICKUP_CONTEXT.search(text) and PICKUP_PRICING.search(money_text)
    if FINANCIAL.search(money_text) or CONDITIONAL_FEE.search(money_text) or pickup_fee:
        return "money"
    if REPEAT.search(text) or len(set(DATED_NO_SHOW.findall(text.casefold()))) > 1:
        return "repeat_miss"
    question = visit_question(normalized)
    if question and not disputes_absence(text):
        return question
    if unverified_update(text):
        return "visit_update"
    if FRUSTRATED.search(text):
        return "complaint" if sentiment_only(text) or QUALIFIED_MISS.search(text) else "unknown"
    if MISSED_VISIT.search(normalized) or (REPORTED_MISS.search(normalized) and any(
            HELP_REQUEST.fullmatch(part.strip(" :¿¡-")) for part in CLAUSE_BREAK.split(normalized))):
        return "pickup"
    return spanish


def features(text):
    text = re.sub(r"\bpick[- ]up\b", "pickup", text.lower())
    return Counter(word for word in WORDS.findall(text) if word not in STOP)


def similarity(a, b):
    dot = sum(count * b[token] for token, count in a.items())
    norm = math.sqrt(sum(n * n for n in a.values()) * sum(n * n for n in b.values()))
    return dot / norm if norm else 0.0


PROTOTYPES = [(label, features(text)) for label, texts in EXAMPLES.items() for text in texts]


def read_intent(text):
    """Nearest-example classifier; its heuristic threshold is not calibrated confidence."""
    explicit = explicit_intent(text)
    if explicit:
        return explicit
    words = features(text)
    if not words:
        return "unknown"
    scores = {label: 0.0 for label in EXAMPLES}
    for label, prototype in PROTOTYPES:
        scores[label] = max(scores[label], similarity(words, prototype))
    best, second = sorted(scores, key=scores.get, reverse=True)[:2]
    if scores[best] < 0.24 or scores[best] - scores[second] < 0.06:
        return "unknown"
    if best == "pickup" and not (PICKUP_CONTEXT.search(text.replace("-", "")) and QUALIFIED_MISS.search(text)):
        return "unknown"
    return best
