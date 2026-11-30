"""Why an action was refused, in words the owner understands (E13: no silent failures).

Every place that can refuse an action uses a code from here: the api when an approval is
refused (web or WhatsApp), and google-gateway when an approved action fails its last checks
before execution. Each code carries a short title, what happened and what to do next, and the
rule behind it with its threat or failure ID from docs/02-threat-model.md. The web app shows
all three; WhatsApp gets the same text. One catalog, so the two channels never disagree.

The texts are fixed strings from code. Nothing from an email or from the model goes into them.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Refusal:
    code: str
    title: str  # one line: what happened
    detail: str  # what it means and what to do now
    rule: str  # why the system refuses this
    threat: str | None  # the ID in docs/02-threat-model.md, or None for plain bookkeeping


_ALL = (
    # --- Refused at approval time (api) -------------------------------------------------
    Refusal(
        code="expired",
        title="הפעולה פגה",
        detail=(
            "פעולות שממתינות לאישור פגות בסוף יום העבודה. מה שאושר אחרי זה עלול להיות לא נכון:"
            " מועד שהוצע כבר נתפס, או שהשיחה התקדמה. אם עדיין צריך, אפשר לבקש מהסוכן הצעה חדשה."
        ),
        rule="אישור תקף רק לפעולה עדכנית. פעולה ישנה לא מבוצעת גם אם מאשרים אותה.",
        threat="E7",
    ),
    Refusal(
        code="hash_mismatch",
        title="התוכן השתנה מאז שהוצג",
        detail="מה שאישרת שונה ממה ששמור עכשיו, ולכן האישור לא נקלט. רעננו ואשרו את הגרסה העדכנית.",
        rule="אישור קשור לטביעת האצבע של התוכן המדויק. כל שינוי, אפילו תו אחד, מבטל אותו.",
        threat="T3",
    ),
    Refusal(
        code="already_approved",
        title="הפעולה כבר אושרה",
        detail="היא אושרה קודם, אולי בערוץ השני (ווטסאפ או האתר). אין צורך לאשר שוב.",
        rule="כל אישור תקף לפעם אחת בלבד, כדי שאותה פעולה לא תבוצע פעמיים.",
        threat="E8",
    ),
    Refusal(
        code="already_rejected",
        title="הפעולה כבר נדחתה",
        detail="היא נדחתה קודם, אולי בערוץ השני. כדי לשלוח בכל זאת, אפשר לבקש מהסוכן הצעה חדשה.",
        rule="החלטה שהתקבלה סופית. כפתור ישן לא יכול להחיות פעולה שנדחתה.",
        threat="T10",
    ),
    Refusal(
        code="already_failed",
        title="הפעולה כבר נכשלה",
        detail="היא אושרה, אבל הבדיקות האחרונות לפני השליחה עצרו אותה. הסיבה מופיעה בהיסטוריה.",
        rule="פעולה שנעצרה לא נשלחת שוב מעצמה.",
        threat="E13",
    ),
    Refusal(
        code="not_found",
        title="הפעולה לא נמצאה",
        detail="אולי הקישור ישן. כל הפעולות שממתינות לך נמצאות בתור האישורים.",
        rule="כל משתמש רואה רק את הפעולות שלו, ומזהה של פעולה אחרת לא מגלה אם היא קיימת.",
        threat="T13",
    ),
    Refusal(
        code="paused",
        title="הסוכן מושהה",
        detail="בזמן השהיה שום פעולה לא מאושרת ולא נשלחת. מחדשים את הפעילות במסך האבטחה באתר.",
        rule="עצירת חירום עוצרת הכול, וחידוש דורש כניסה לאתר ולא רק הודעה.",
        threat="T11",
    ),
    # --- Refused after approval, by google-gateway's last checks ---------------------------
    Refusal(
        code="slot_taken",
        title="המועד כבר לא פנוי",
        detail=(
            "בין ההצעה לאישור נכנס משהו ליומן באותה שעה, ולכן המייל לא נשלח."
            " אפשר לבקש מהסוכן מועדים חדשים."
        ),
        rule="רגע לפני השליחה היומן נבדק שוב, כדי לא להציע מועד תפוס.",
        threat="E1",
    ),
    Refusal(
        code="recipient_not_in_thread",
        title="נמען שלא היה בשיחה",
        detail="המייל היה אמור להגיע למישהו שלא השתתף בשיחה המקורית, ולכן הוא נעצר.",
        rule=(
            "הסוכן עונה רק למי שכבר בשיחה. נמען חדש דורש אישור מפורש,"
            " כדי שמייל זדוני לא ינצל אותו לפנות לאחרים."
        ),
        threat="T5",
    ),
    Refusal(
        code="no_valid_approval",
        title="לא נמצא אישור תקף",
        detail="הפעולה הגיעה לביצוע בלי רשומת אישור שלא נוצלה, ולכן היא נעצרה. שום דבר לא נשלח.",
        rule="רק רשומת אישור במסד הנתונים מתירה שליחה. טקסט, במייל או בכל מקום אחר, לא נחשב אישור.",
        threat="T3",
    ),
    Refusal(
        code="content_changed",
        title="התוכן השתנה אחרי האישור",
        detail="מה שעמד להישלח שונה ממה שאישרת, ולכן הוא נעצר. שום דבר לא נשלח.",
        rule="לפני שליחה משווים שלוש טביעות אצבע: של האישור, של הפעולה ושל התוכן עצמו.",
        threat="T3",
    ),
    Refusal(
        code="user_not_active",
        title="הסוכן הושהה לפני השליחה",
        detail="האישור נקלט, אבל הסוכן הושהה לפני שהמייל יצא, ולכן הוא לא נשלח.",
        rule="עצירת חירום גוברת גם על פעולה שכבר אושרה.",
        threat="T11",
    ),
    Refusal(
        code="token_rejected",
        title="Google דחה את ההרשאה",
        detail="החיבור לחשבון Google פג או בוטל, ולכן המייל לא נשלח. מחברים מחדש במסך האבטחה.",
        rule="רק שירות אחד מחזיק את ההרשאה ל-Google. כשהיא לא תקפה, שום דבר לא נשלח.",
        threat="T16",
    ),
    Refusal(
        code="send_error",
        title="השליחה נכשלה",
        detail="Gmail לא קיבל את המייל. שום דבר לא נשלח, ואפשר לבקש מהסוכן לנסות שוב.",
        rule="כשל לא נבלע בשקט: הוא נרשם ואתה מקבל הודעה.",
        threat="E13",
    ),
    Refusal(
        code="interrupted",
        title="השליחה נקטעה",
        detail=(
            "השירות נעצר באמצע ולא ידוע בוודאות שהמייל יצא, ולכן הוא לא נשלח שוב. כדאי לבדוק בתיבה."
        ),
        rule="מייל לא נשלח פעמיים: אחרי תקלה בודקים ב-Gmail אם הוא כבר יצא, ובספק לא שולחים.",
        threat="E8",
    ),
)

REFUSALS: dict[str, Refusal] = {r.code: r for r in _ALL}

UNKNOWN = Refusal(
    code="unknown",
    title="הפעולה לא בוצעה",
    detail="משהו השתבש, ושום דבר לא נשלח. אפשר לנסות שוב או לבדוק בהיסטוריה.",
    rule="בספק, הסוכן לא שולח.",
    threat=None,
)


def refusal(code: str | None) -> Refusal:
    """The refusal for a code; an unknown code still gets a safe, honest message."""
    return REFUSALS.get(code or "", UNKNOWN)


# google-gateway's executor records a few reasons under names that mean something else at
# approval time (its "hash_mismatch" is content changed after approval, not before).
_FAILURE_ALIASES = {"hash_mismatch": "content_changed"}


def for_failure(reason: str | None) -> Refusal:
    """The refusal for a failure_reason that google-gateway stored on a failed action."""
    return refusal(_FAILURE_ALIASES.get(reason or "", reason))


def as_text(code: str | None) -> str:
    """The plain-text form for WhatsApp: title, then what to do, then the rule."""
    r = refusal(code)
    return f"{r.title}. {r.detail}\nלמה: {r.rule}"
