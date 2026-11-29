import re

from messages import plain_spanish


WRONG_RETURN = re.compile(
    r"\b(?:wrong|different|another|other|separate|mixed[- ]up) (?:order|return|rma|(?:shipping )?label|parcel|item|package)\b|"
    r"\b(?:orders|returns|labels) (?:are |got )?(?:mixed up|swapped)\b|"
    r"\b(?:mixed up|confused|swapped) (?:my|the|our|two) (?:orders|returns|labels)\b|"
    r"\b(?:not|isn't|wasn't) (?:for )?(?:this|that|my) (?:order|return|parcel|package)\b|"
    r"\b(?:otro|distinto) (?:pedido|paquete|articulo)|\b(?:otra|distinta) (?:devolucion|etiqueta|caja)|"
    r"\b(?:pedido|devolucion|paquete|etiqueta) (?:equivocad[oa]|incorrect[oa]|distint[oa])\b|"
    r"\b(?:me (?:he equivocado|equivoque) de|confundi (?:los|las)) (?:pedidos?|devolucion(?:es)?|etiquetas?)\b")
LINKED_ITEM = re.compile(r"\b(?:link|email|thread|label) (?:(?:is|was) (?:for|about)|shows|says|mentions|lists)|"
                         r"\b(?:enlace|correo|etiqueta) (?:(?:es|era) (?:de|para)|pone|menciona|dice)\b")
INTENDED_ITEM = re.compile(r"\b(?:the (?:return|item|pickup) (?:i (?:meant|missed|wanted)|i'm (?:asking|writing) about)|"
                           r"i (?:meant|was referring to)|(?:it's|it is) .{1,40}? that (?:needs|i need) "
                           r"(?:collecting|picking up|to be (?:collected|picked up))|lo que (?:falta|quiero devolver)|la que falta)\b")

DESCRIPTOR = (r"(?:(?:the |my |our |one |a |el |la |una? )?(?:smaller|larger|small|big|large|first|second|other|"
              r"little|heavy|light|blue|red|white|black|grande|pequen[oa]|primer[oa]?|segund[oa]|otr[oa])"
              r"(?: (?:one|box|parcel|package|carton|caja|paquete))?)")
TAKEN = re.compile(rf"\b(?:took|collected|picked up|se llevo|recogio|retiro|entregue)\s+({DESCRIPTOR})\b")
LEFT = re.compile(rf"\b(?:left|still have|still got|kept|dejo|tengo|me queda|aun conservo)\s+({DESCRIPTOR})\b|"
                  rf"\b({DESCRIPTOR}) (?:is still (?:here|with me)|sigue (?:aqui|conmigo))\b")
MULTIPLE = re.compile(r"\b(?:two|three|both|2|3|dos|tres|amb[ao]s) (?:boxes|cartons|parcels|packages|returns|cajas|paquetes|bultos)\b")
ONE_TAKEN = re.compile(r"\b(?:only (?:one|1) (?:of .{1,24} )?(?:was |got )?(?:collected|picked up)|"
                       r"(?:only )?(?:one|1) (?:box|parcel|package) (?:was |got )(?:collected|picked up)|"
                       r"(?:took|collected|picked up|se llev(?:o|aron)|recogi(?:o|eron)) (?:just |only |solo )?(?:one|two|1|2|un[oa]|dos)\b)")
COLLECTION_REPORT = re.compile(r"\b(?:(?:he|she|they|driver|courier) (?:took|collected|picked up)|"
                               r"(?:was|got|has been) (?:collected|picked up)|recogi(?:o|eron)|se llev(?:o|aron))\b")
REMAINDER = re.compile(r"\b(?:is still (?:here|with me)|one (?:was |got )?left|the (?:last|remaining) one|"
                       r"(?:aqui |me )?queda (?:el|la|uno|una)|sigue (?:aqui|conmigo))\b")
TRANSFERRED_ITEM = re.compile(
    r"\b(?:(?:has|have|had) (?:already )?(?:gone back|been (?:sent back|returned|collected))|"
    r"went back(?: already)?|(?:i|we) (?:already )?(?:sent|shipped|posted) [^,.;!?]{1,48}? back|"
    r"(?:was|were) (?:already )?(?:sent back|returned|collected)|(?:i|we) (?:already )?(?:sent back|returned)|"
    r"(?:ya )?(?:le )?(?:entregue|di) [^.,;!?]{1,48}? al (?:mensajero|repartidor)|"
    r"(?:ya )?(?:he |hemos )(?:devuelto|enviado)|ya (?:devolvi|devolvimos|mande|enviamos)|"
    r"(?:ya )?(?:se (?:devolvio|devolvieron)|fue(?:ron)? devuelt[oa]s?))\b")
REMAINING_ITEM = re.compile(
    r"\b(?:pick ?up|collect|take back|recoger|recoj\w+|retir\w+) (?:just |only |solo |solamente )|"
    r"\b(?:just|only|solo|solamente) .{1,55}?\b(?:needs?|queda|falta|recoger|recojan?|recogida|to (?:collect|pick up))\b|"
    r"\b(?:solo (?:queda|falta)|(?:the )?remaining (?:item|parcel|package))\b|"
    r"\b(?:still needs? (?:collecting|picking up)|still (?:needs?|awaits?) collection|queda por recoger)\b")
REFERENCE = re.compile(r"\b(?=[a-z0-9-]*\d)(?:[a-z]{1,8}-?\d[a-z0-9-]*|\d{3,20})\b", re.I)
LINKED_RETURN = re.compile(r"\b(?:return|pickup|devolucion|recogida)\s*(?:(?:id|number|no\.?|numero|ref(?:erence)?)\s*)?[#:]?\s*(p\d{3,})\b")
LABEL_REPLY = re.compile(
    r"(?:(?:yes |si )?(?:(?:the |my |el |la )?(?:label|parcel|reference|number|tracking|etiqueta|referencia|numero)"
    r"(?: (?:on|of|for|de|en) (?:the |my |la |el )?(?:(?:remaining|big|large|small|other|grande|otra) )?"
    r"(?:box|one|parcel|caja|paquete))?(?: (?:says|reads|is|es|dice|pone))?|"
    r"(?:i still have|i have|me queda|tengo|sigo teniendo)) )?([a-z0-9-]+)")


def parcel_details(text):
    text = plain_spanish(text).replace("’", "'")
    taken, left = TAKEN.search(text), LEFT.search(text)
    details = {}
    if taken:
        details["collected"] = taken[1]
    if left:
        details["remaining"] = left[1] or left[2]
    return details


def parcel_issue(text, case_id=None):
    text = plain_spanish(text).replace("’", "'")
    if case_id and any(code.upper() != case_id for code in LINKED_RETURN.findall(text)):
        return "return_mismatch"
    if WRONG_RETURN.search(text) or (LINKED_ITEM.search(text) and INTENDED_ITEM.search(text)):
        return "return_mismatch"
    if TRANSFERRED_ITEM.search(text) and REMAINING_ITEM.search(text):
        return "partial_collection"
    details = parcel_details(text)
    if (len(details) == 2 or (MULTIPLE.search(text) and (details.get("collected") or ONE_TAKEN.search(text)))
            or (COLLECTION_REPORT.search(text) and REMAINDER.search(text))):
        return "partial_collection"
    return None


def reference_in(text):
    found = set(REFERENCE.findall(text.upper()))
    return found.pop() if len(found) == 1 else None


def remaining_reference(text):
    answer = " ".join(re.sub(r"[:,.!¡#]", " ", plain_spanish(text)).split())
    match = LABEL_REPLY.fullmatch(answer)
    return reference_in(match[1]) if match else None
