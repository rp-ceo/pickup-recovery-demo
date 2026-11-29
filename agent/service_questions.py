import re

from messages import plain_spanish


LABEL = re.compile(r"\b(?:qr|printer|print(?:ed|ing)? (?:it|(?:a |the |my )?(?:shipping |return )?label)|"
                   r"paper(?:less)? label|label[- ]free|digital label|impresora|imprim\w*|etiqueta (?:digital|en papel))\b")
TEXT_ON_ARRIVAL = re.compile(
    r"\b(?:(?:driver|courier|they|he|she|you) (?:please )?(?:send (?:me )?(?:a |an )?(?:text|sms|message)|"
    r"(?:text|message|sms) me)|(?:text|message|sms) (?:me )?(?:on|when|before) |(?:ping|message) my (?:phone|mobile)|(?:mandar|enviar)(?:me)? (?:un )?(?:sms|mensaje)|"
    r"(?:me )?(?:avise|avisa|avisar|escriba)(?:me)? (?:por|al) (?:mensaje|movil|sms)|(?:sms|mensaje) (?:al llegar|cuando))\b|"
    r"^(?:please )?(?:text me|por sms)(?:,? (?:please|por favor))?[.! ]*$")
HEARING = re.compile(r"\b(?:deaf|hard of hearing|(?:can't|cannot|won't|unable to) hear (?:the |my )?(?:bell|doorbell|buzzer)|"
                     r"sord[oa]|discapacidad auditiva|no (?:oigo|puedo oir) (?:el )?timbre)\b")
NO_PRINTER = re.compile(r"\b(?:no (?:access to (?:a |the )?)?printer|(?:don't|do not) have (?:a |my )?printer|"
                        r"(?:can't|cannot|unable to) print|sin impresora|no tengo impresora|no puedo imprimir)\b")
PRICE = re.compile(
    r"\b(?:how much (?!longer|time)|(?:what (?:will|does)|does|will|would) .{0,35}\bcost|who (?:pays|covers)|is (?:there |it |this |the ).{0,35}\b(?:fee|free|charge)|"
    r"(?:will|would|do) .{0,28}\b(?:charge me|be charged|cost me|have to pay|be free)|(?:do|will) i pay|"
    r"(?:are|is) .{0,28}\b(?:at no charge|free of charge)|cuanto (?:me |nos )?(?:cuesta|costara|vale|cobrar\w*)|"
    r"(?:es|sera|sale) (?:.{0,22} )?gratis|(?:hay|tiene) (?:algun |un )?(?:cargo|coste)|quien (?:paga|cubre)|"
    r"(?:tengo|tendre) que pagar|(?:me|nos) (?:vais a cobrar|cobraran))\b")
DISPUTE = re.compile(r"\b(?:compensat\w*|reimburs\w*|refund|waiv\w*|voucher|money back|"
                     r"(?:was|were|been|already|you|they|store|shop|carrier) (?:already )?charged|"
                     r"(?:paid|billed|debited|overcharged|cobraron|cobrado|pague|reembolso|compensacion))\b|[€$£]\s*\d")


def service_question(text):
    text = plain_spanish(text).replace("’", "'")
    if TEXT_ON_ARRIVAL.search(text):
        return "arrival_text"
    if HEARING.search(text):
        return "arrival_access"
    if LABEL.search(text):
        return "label_requirements"
    return None


def asks_price(text):
    text = plain_spanish(text).replace("’", "'")
    return bool(PRICE.search(text) and not DISPUTE.search(text))
