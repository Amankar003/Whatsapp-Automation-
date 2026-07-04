"""
Core business tools for the LangGraph agent.

These tools allow the LLM to fetch dynamic pricing, timings,
perform calculations, search knowledge, send media, and trigger
business processes like bookings.
"""

from langchain_core.tools import tool
from loguru import logger

from app.config import get_business_config
from app.rag import search_knowledge


# ============================================
# Knowledge Base (RAG)
# ============================================

@tool
def ask_knowledge_base(query: str) -> str:
    """
    Search the business knowledge base for information.
    Use this tool when the user asks about pricing, timings, location, FAQs, or policies.
    """
    logger.info(f"Tool invoked: ask_knowledge_base(query='{query}')")
    results = search_knowledge(query)

    if not results:
        return "No relevant information found in the knowledge base."

    return "\n\n".join([r["content"] for r in results])


# ============================================
# Business Data Tools
# ============================================

@tool
def get_membership_plans() -> str:
    """
    Get the current membership plans, pricing, and features for the gym.
    Use this when the user asks for pricing or plans.
    """
    business = get_business_config()
    plans = business.get("membership_plans", [])
    if not plans:
        return "No plans are currently configured."

    response = "Here are our current plans:\n\n"
    for plan in plans:
        features = ", ".join(plan.get("features", []))
        response += f"🔹 *{plan.get('name')}*: {plan.get('price')} {plan.get('currency')} ({plan.get('duration')})\n"
        response += f"Features: {features}\n\n"

    return response.strip()


@tool
def get_gym_timings() -> str:
    """
    Get the gym's opening and closing hours for different days of the week.
    Use this when the user asks about timings, when the gym is open, or holidays.
    """
    business = get_business_config()
    hours = business.get("hours", {})
    if not hours:
        return "Timings are not currently configured."

    response = "The gym timings are:\n"
    for day, time in hours.items():
        formatted_day = day.replace("_", " ").title()
        response += f"- {formatted_day}: {time}\n"

    return response


@tool
def get_trainers() -> str:
    """
    Get information about the gym's personal trainers, their specializations, and bios.
    Use this when the user asks about personal training or specific trainers.
    """
    business = get_business_config()
    trainers = business.get("trainers", [])
    if not trainers:
        return "No trainer information is currently available."

    response = "Our expert trainers:\n\n"
    for t in trainers:
        certs = ", ".join(t.get("certifications", []))
        response += f"🏋️ *{t.get('name')}*\n"
        response += f"Specialization: {t.get('specialization')} ({t.get('experience')} experience)\n"
        response += f"Certifications: {certs}\n"
        response += f"Bio: {t.get('bio')}\n\n"

    return response.strip()


# ============================================
# Health Tools
# ============================================

@tool
def calculate_bmi(weight_kg: float, height_cm: float) -> str:
    """
    Calculate Body Mass Index (BMI) given weight in kilograms and height in centimeters.
    Use this when the user asks to check their BMI or gives their height and weight.
    """
    if height_cm <= 0 or weight_kg <= 0:
        return "Invalid weight or height provided."

    height_m = height_cm / 100
    bmi = weight_kg / (height_m * height_m)

    category = "Underweight"
    if bmi >= 18.5: category = "Normal weight"
    if bmi >= 25.0: category = "Overweight"
    if bmi >= 30.0: category = "Obese"

    return f"Calculated BMI: {bmi:.1f}. Category: {category}."


# ============================================
# Booking Tools
# ============================================

@tool
def book_trial_session(name: str, phone: str, preferred_date: str) -> str:
    """
    Book a free trial session for a prospective member.
    You MUST ask the user for their name and preferred date before calling this tool.
    The phone number is available in the chat context.
    """
    logger.info(f"Booking trial for {name} ({phone}) on {preferred_date}")

    from app.crm import log_booking

    success = log_booking(name, phone, preferred_date)

    if success:
        return (
            f"Success! I have booked a trial session for {name} on {preferred_date}. "
            f"Our team has been notified and will contact you at {phone} to confirm the exact time slot."
        )
    else:
        return (
            f"I have noted down your request for a trial session on {preferred_date}, {name}. "
            f"Due to a temporary system delay, I couldn't log it directly, but our team will reach out at {phone} soon."
        )


# ============================================
# Media Tools
# ============================================

@tool
def list_available_media() -> str:
    """
    Get a list of all available media files (photos, brochures, diet plans, workout plans, videos).
    Use this to see what media you can send to the user.
    """
    from app.config import get_media_config
    media_dict = get_media_config()

    if not media_dict:
        return "No media files available."

    response = "Available Media:\n"
    for category, items in media_dict.items():
        response += f"\n--- {category.replace('_', ' ').title()} ---\n"
        for item in items:
            has_url = bool(item.get("url") or item.get("whatsapp_media_id"))
            status = "✅" if has_url else "⚠️ (not uploaded yet)"
            response += f"- ID: '{item['id']}' {status} — {item.get('description', '')}\n"

    return response


@tool
async def send_media_to_user(media_id: str, phone: str) -> str:
    """
    Send a specific media file (photo, video, document) to the user's WhatsApp.
    You MUST provide the exact media_id (use list_available_media to find it) and the user's phone number.
    """
    from app.config import get_media_config
    import app.whatsapp as wa

    media_dict = get_media_config()
    media_obj = None

    # Search for the media_id across all categories
    for category, items in media_dict.items():
        for item in items:
            if item["id"] == media_id:
                media_obj = item
                break
        if media_obj:
            break

    if not media_obj:
        return f"Error: Media ID '{media_id}' not found. Use list_available_media to see valid IDs."

    # Get the URL or WhatsApp media_id
    url = media_obj.get("url", "")
    wa_media_id = media_obj.get("whatsapp_media_id", "")

    if not url and not wa_media_id:
        logger.warning(f"Media '{media_id}' has no URL or whatsapp_media_id configured")
        return f"Sorry, the media '{media_id}' hasn't been uploaded yet. Please contact the admin to configure it."

    try:
        m_type = media_obj.get("type")
        caption = media_obj.get("description", "")

        if m_type == "image":
            await wa.send_image(to=phone, url=url, media_id=wa_media_id, caption=caption)
        elif m_type == "video":
            await wa.send_video(to=phone, url=url, media_id=wa_media_id, caption=caption)
        elif m_type == "document":
            filename = media_obj.get("filename", "")
            await wa.send_document(to=phone, url=url, media_id=wa_media_id, caption=caption, filename=filename)
        else:
            return f"Error: Unsupported media type '{m_type}'"

        logger.info(f"Sent media '{media_id}' to {phone}")
        return f"Successfully sent '{media_id}' to the user."

    except Exception as e:
        logger.error(f"Failed to send media {media_id}: {e}")
        return f"Error sending media: {str(e)}"
