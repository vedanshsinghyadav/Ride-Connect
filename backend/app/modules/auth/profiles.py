from app.models.auth import User


def public_profile(user: User, viewer: User) -> dict:
    """What one student may see about another. Full names are only for verified students."""
    profile = user.profile
    name = (profile.full_name.strip() if profile else "") or "Student"
    return {
        "id": user.id,
        "name": name if viewer.is_verified_student or viewer.id == user.id else name.split()[0],
        "department": profile.department if profile else None,
        "campus": profile.campus if profile else None,
        "is_verified_student": user.is_verified_student,
    }
