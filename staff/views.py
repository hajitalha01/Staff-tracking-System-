import json
import base64
import logging

from django.shortcuts import render
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from staff.models import StaffProfile
from admin_panel.models import Center, EmergencyAlert, Attendance, Notification, LocationChangeRequest
from django.utils import timezone
from django.db.models import Count, Q, Sum
from datetime import timedelta
from .face_verification import verify_faces
from .geofence import is_inside_geofence, haversine_distance, GEOFENCE_RADIUS
from .ai.assistant_service import process_teacher_question
from .ai.admin_ai_service import process_admin_request

logger = logging.getLogger(__name__)


def get_staff_context(user):
    try:
        staff = StaffProfile.objects.select_related(
            'user', 'assigned_center'
        ).get(user=user)
    except StaffProfile.DoesNotExist:
        staff = None
    return staff


@login_required
def home(request):
    staff = get_staff_context(request.user)
    ctx = {'staff': staff}
    if staff and staff.assigned_center:
        ctx['user_center'] = staff.assigned_center.center_name
        center = staff.assigned_center
        ctx['center_configured'] = center.latitude is not None and center.longitude is not None
        ctx['can_reconfigure_location'] = staff.can_reconfigure_location
    else:
        ctx['user_center'] = 'Not assigned'
        ctx['center_configured'] = False
        ctx['can_reconfigure_location'] = False
    ctx['show_set_center'] = not ctx['center_configured'] or ctx['can_reconfigure_location']

    today = timezone.localtime(timezone.now()).date()
    try:
        today_attendance = Attendance.objects.get(staff=request.user, date=today)
        ctx['has_checked_in'] = today_attendance.check_in_time is not None
        ctx['has_checked_out'] = today_attendance.check_out_time is not None
    except Attendance.DoesNotExist:
        ctx['has_checked_in'] = False
        ctx['has_checked_out'] = False

    logger.debug(
        'StaffHome — user=%s, today=%s, checked_in=%s, checked_out=%s',
        request.user.username, today,
        ctx['has_checked_in'], ctx['has_checked_out']
    )

    return render(request, 'staff/home.html', ctx)


@login_required
def dashboard(request):
    staff = get_staff_context(request.user)
    ctx = {'staff': staff}
    if staff and staff.assigned_center:
        ctx['user_center'] = staff.assigned_center.center_name
        center = staff.assigned_center
        ctx['center_configured'] = center.latitude is not None and center.longitude is not None
        ctx['can_reconfigure_location'] = staff.can_reconfigure_location
        ctx['center_latitude'] = float(center.latitude) if center.latitude else None
        ctx['center_longitude'] = float(center.longitude) if center.longitude else None
        ctx['GEOFENCE_RADIUS'] = center.allowed_radius or GEOFENCE_RADIUS
    else:
        ctx['user_center'] = 'Not assigned'
        ctx['center_configured'] = False
        ctx['can_reconfigure_location'] = False
        ctx['center_latitude'] = None
        ctx['center_longitude'] = None
        ctx['GEOFENCE_RADIUS'] = GEOFENCE_RADIUS
    ctx['show_set_center'] = not ctx['center_configured'] or ctx['can_reconfigure_location']

    today = timezone.localtime(timezone.now()).date()
    try:
        today_attendance = Attendance.objects.get(staff=request.user, date=today)
        ctx['has_checked_in'] = today_attendance.check_in_time is not None
        ctx['has_checked_out'] = today_attendance.check_out_time is not None
        ctx['today_check_in'] = today_attendance.check_in_time.strftime('%I:%M %p') if today_attendance.check_in_time else None
        ctx['today_check_out'] = today_attendance.check_out_time.strftime('%I:%M %p') if today_attendance.check_out_time else None
        if today_attendance.working_hours:
            total_secs = int(today_attendance.working_hours.total_seconds())
            h = total_secs // 3600
            m = (total_secs % 3600) // 60
            ctx['today_working_hours'] = f'{h}h {m}m'
        else:
            ctx['today_working_hours'] = None
    except Attendance.DoesNotExist:
        ctx['has_checked_in'] = False
        ctx['has_checked_out'] = False
        ctx['today_check_in'] = None
        ctx['today_check_out'] = None
        ctx['today_working_hours'] = None

    logger.debug(
        'StaffDashboard — user=%s, today=%s, checked_in=%s, checked_out=%s, check_in=%s, check_out=%s',
        request.user.username, today,
        ctx['has_checked_in'], ctx['has_checked_out'],
        ctx['today_check_in'], ctx['today_check_out']
    )

    return render(request, 'staff/dashboard.html', ctx)


@login_required
def verify_face(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    user = request.user
    if user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({'success': False, 'error': 'Only staff members can use face verification.'})

    try:
        profile = StaffProfile.objects.get(user=user)
    except StaffProfile.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Staff profile not found.'})

    if not profile.profile_photo:
        return JsonResponse({'success': False, 'error': 'No profile photo on record. Contact admin.'})

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid request body.'})

    image_data = data.get('image')
    if not image_data:
        return JsonResponse({'success': False, 'error': 'No image data received.'})

    try:
        if ';base64,' in image_data:
            image_data = image_data.split(';base64,')[1]
        selfie_bytes = base64.b64decode(image_data)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Invalid image data.'})

    verified, confidence, message = verify_faces(
        profile.profile_photo.path, selfie_bytes
    )

    return JsonResponse({
        'success': True,
        'verified': verified,
        'confidence': confidence,
        'message': message,
    })


@login_required
def verify_location(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    user = request.user
    if user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({'success': False, 'error': 'Only staff members can check in.'})

    try:
        profile = StaffProfile.objects.select_related('assigned_center').get(user=user)
    except StaffProfile.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Staff profile not found.'})

    center = profile.assigned_center
    if not center:
        return JsonResponse({'success': False, 'error': 'You are not assigned to any center.'})

    if not center.latitude or not center.longitude:
        return JsonResponse({'success': False, 'error': 'Your assigned center has no GPS coordinates configured. Contact admin.'})

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid request body.'})

    user_lat = data.get('latitude')
    user_lng = data.get('longitude')
    if user_lat is None or user_lng is None:
        return JsonResponse({'success': False, 'error': 'Location data not received.'})

    try:
        user_lat = float(user_lat)
        user_lng = float(user_lng)
    except (ValueError, TypeError):
        return JsonResponse({'success': False, 'error': 'Invalid location data.'})

    allowed_radius = center.allowed_radius or GEOFENCE_RADIUS
    inside, distance = is_inside_geofence(
        user_lat, user_lng,
        center.latitude, center.longitude,
        allowed_radius
    )

    return JsonResponse({
        'success': True,
        'inside': inside,
        'distance': distance,
        'allowed_radius': allowed_radius,
        'center_latitude': float(center.latitude),
        'center_longitude': float(center.longitude),
        'center_name': center.center_name,
        'message': f'You are {distance:.0f}m from {center.center_name} (allowed: {allowed_radius}m).'
    })


@login_required
def check_in(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    user = request.user
    if user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({'success': False, 'error': 'Only staff members can check in.'})

    today = timezone.localtime(timezone.now()).date()
    if Attendance.objects.filter(staff=user, date=today).exists():
        return JsonResponse({'success': False, 'error': 'You have already checked in today.'})

    try:
        profile = StaffProfile.objects.select_related('assigned_center').get(user=user)
    except StaffProfile.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Staff profile not found.'})

    now_local = timezone.localtime(timezone.now())
    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        body = {}

    user_lat = body.get('latitude')
    user_lng = body.get('longitude')
    distance = None
    gps_verified = False
    allowed_radius = GEOFENCE_RADIUS
    if user_lat is not None and user_lng is not None and profile.assigned_center and profile.assigned_center.latitude:
        try:
            center = profile.assigned_center
            allowed_radius = center.allowed_radius or GEOFENCE_RADIUS
            inside, distance = is_inside_geofence(
                float(user_lat), float(user_lng),
                center.latitude, center.longitude,
                allowed_radius
            )
            if inside:
                gps_verified = True
        except (ValueError, TypeError):
            pass

    if distance is not None and not inside:
        return JsonResponse({
            'success': False,
            'error': f'You are outside your assigned center ({distance:.0f}m). Move within {allowed_radius}m to mark attendance.'
        })

    Attendance.objects.create(
        staff=user,
        center=profile.assigned_center,
        date=today,
        check_in_time=now_local.time(),
        check_in_latitude=user_lat,
        check_in_longitude=user_lng,
        distance_from_center=distance,
        status=Attendance.Status.PRESENT,
        gps_verified=gps_verified,
        verification_status=body.get('verification_status', Attendance.VerificationStatus.VERIFIED),
        verification_method=body.get('verification_method', 'Face Verification'),
        verified_at=timezone.now() if body.get('verification_status') == 'Verified' else None,
    )

    return JsonResponse({
        'success': True,
        'message': 'Checked in successfully.',
        'check_in_time': now_local.strftime('%I:%M %p'),
        'gps_verified': gps_verified,
        'distance': distance,
    })


@login_required
def check_out(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    user = request.user
    if user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({'success': False, 'error': 'Only staff members can check out.'})

    today = timezone.localtime(timezone.now()).date()

    try:
        attendance = Attendance.objects.get(staff=user, date=today)
    except Attendance.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Please check in first.'})

    if attendance.check_out_time is not None:
        return JsonResponse({'success': False, 'error': 'You have already checked out today.'})

    now_local = timezone.localtime(timezone.now())
    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        body = {}

    user_lat = body.get('latitude')
    user_lng = body.get('longitude')

    if user_lat is not None and user_lng is not None and attendance.center and attendance.center.latitude:
        try:
            center = attendance.center
            allowed_radius = center.allowed_radius or GEOFENCE_RADIUS
            inside, distance = is_inside_geofence(
                float(user_lat), float(user_lng),
                center.latitude, center.longitude,
                allowed_radius
            )
            if not inside:
                return JsonResponse({
                    'success': False,
                    'error': f'You are outside your assigned center ({distance:.0f}m). Move within {allowed_radius}m to mark attendance.'
                })
        except (ValueError, TypeError):
            pass

    attendance.check_out_time = now_local.time()
    if user_lat is not None and user_lng is not None:
        try:
            attendance.check_out_latitude = float(user_lat)
            attendance.check_out_longitude = float(user_lng)
        except (ValueError, TypeError):
            pass

    check_in_dt = timezone.make_aware(
        timezone.datetime.combine(today, attendance.check_in_time),
        timezone.get_current_timezone(),
    )
    attendance.working_hours = now_local - check_in_dt
    attendance.verification_status = body.get('verification_status', Attendance.VerificationStatus.VERIFIED)
    attendance.verification_method = body.get('verification_method', 'Face Verification')
    attendance.verified_at = timezone.now() if body.get('verification_status') == 'Verified' else None
    attendance.save()

    total_secs = int(attendance.working_hours.total_seconds())
    h = total_secs // 3600
    m = (total_secs % 3600) // 60

    return JsonResponse({
        'success': True,
        'message': 'Checked out successfully.',
        'check_out_time': now_local.strftime('%I:%M %p'),
        'working_hours': f'{h} Hours {m} Minutes',
    })


@login_required
def send_emergency_alert(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    user = request.user
    if user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({'success': False, 'error': 'Only staff members can send emergency alerts.'})

    # Prevent duplicate pending alerts
    if EmergencyAlert.objects.filter(staff=user, status=EmergencyAlert.Status.PENDING).exists():
        return JsonResponse({
            'success': False,
            'error': 'You already have an active emergency alert.'
        })

    try:
        staff = StaffProfile.objects.select_related('assigned_center').get(user=user)
    except StaffProfile.DoesNotExist:
        staff = None

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        data = {}

    latitude = data.get('latitude')
    longitude = data.get('longitude')
    location_address = data.get('location_address', '')

    if latitude is not None:
        try:
            latitude = round(float(latitude), 6)
        except (ValueError, TypeError):
            latitude = None
    if longitude is not None:
        try:
            longitude = round(float(longitude), 6)
        except (ValueError, TypeError):
            longitude = None

    assigned_center = staff.assigned_center if staff and staff.assigned_center else None

    alert = EmergencyAlert.objects.create(
        staff=user,
        assigned_center=assigned_center,
        latitude=latitude,
        longitude=longitude,
        location_address=location_address,
        alert_message=f'Emergency alert from {user.full_name}',
        status=EmergencyAlert.Status.PENDING,
    )

    Notification.objects.create(
        staff=user,
        notification_type=Notification.Type.EMERGENCY,
        message=f'Emergency alert from {user.full_name}',
        related_alert=alert,
    )

    return JsonResponse({
        'success': True,
        'message': 'Emergency Alert Sent Successfully.',
        'alert_id': alert.id,
    })


@login_required
def setup_center_location(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    user = request.user
    if user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({'success': False, 'error': 'Only staff members can set center location.'})

    try:
        profile = StaffProfile.objects.select_related('assigned_center').get(user=user)
    except StaffProfile.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Staff profile not found.'})

    center = profile.assigned_center
    if not center:
        return JsonResponse({'success': False, 'error': 'You are not assigned to any center. Contact admin.'})

    if center.latitude is not None and center.longitude is not None and not profile.can_reconfigure_location:
        return JsonResponse({'success': False, 'error': 'Center location is already configured.'})

    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid request body.'})

    latitude = body.get('latitude')
    longitude = body.get('longitude')
    gps_accuracy = body.get('gps_accuracy')

    if latitude is None or longitude is None:
        return JsonResponse({'success': False, 'error': 'GPS coordinates not received.'})

    if gps_accuracy is None:
        return JsonResponse({'success': False, 'error': 'GPS accuracy not received.'})

    try:
        latitude = round(float(latitude), 6)
        longitude = round(float(longitude), 6)
        gps_accuracy = float(gps_accuracy)
    except (ValueError, TypeError):
        return JsonResponse({'success': False, 'error': 'Invalid GPS data.'})

    center.latitude = latitude
    center.longitude = longitude
    center.gps_accuracy = gps_accuracy
    center.configured_by = user
    center.configured_at = timezone.now()
    center.status = Center.Status.ACTIVE
    center.save()

    if profile.can_reconfigure_location:
        profile.can_reconfigure_location = False
        profile.save()

        LocationChangeRequest.objects.filter(
            teacher=user, status='Approved'
        ).update(status='Completed')

        logger.info(
            'Reconfigure permission EXPIRED — user=%s, center=%s',
            user.username, center.center_name
        )

    logger.info(
        'Center location configured — center=%s, user=%s, lat=%s, lng=%s, accuracy=%sm',
        center.center_name, user.username, latitude, longitude, gps_accuracy
    )

    return JsonResponse({
        'success': True,
        'message': 'Center location configured successfully.',
        'latitude': latitude,
        'longitude': longitude,
        'gps_accuracy': gps_accuracy,
    })


@login_required
def history(request):
    staff = get_staff_context(request.user)
    ctx = {'staff': staff}
    if staff and staff.assigned_center:
        center = staff.assigned_center
        ctx['user_center'] = center.center_name
        ctx['center_configured'] = center.latitude is not None and center.longitude is not None
        ctx['center_district'] = center.district
        ctx['center_city'] = center.city
        ctx['center_address'] = center.complete_address
        ctx['center_latitude'] = center.latitude
        ctx['center_longitude'] = center.longitude
        if ctx['center_configured']:
            ctx['configured_by_name'] = center.configured_by.get_full_name() or center.configured_by.username if center.configured_by else 'Unknown'
            ctx['configured_at'] = center.configured_at.strftime('%d %B %Y, %I:%M %p') if center.configured_at else 'N/A'
        else:
            ctx['configured_by_name'] = 'Not Available'
            ctx['configured_at'] = 'Not Available'
    else:
        ctx['user_center'] = 'Not assigned'
        ctx['center_configured'] = False
        ctx['center_district'] = 'N/A'
        ctx['center_city'] = 'N/A'
        ctx['center_address'] = 'N/A'
        ctx['center_latitude'] = 'Not Available'
        ctx['center_longitude'] = 'Not Available'
        ctx['configured_by_name'] = 'Not Available'
        ctx['configured_at'] = 'Not Available'

    today = timezone.localtime(timezone.now()).date()

    att_filter = request.GET.get('att_filter', '7')
    emg_status = request.GET.get('emg_status', '')

    att_qs = Attendance.objects.filter(staff=request.user)
    if att_filter == '30':
        att_qs = att_qs.filter(date__gte=today - timedelta(days=30))
    elif att_filter == 'month':
        first_of_this = today.replace(day=1)
        end_of_last = first_of_this - timedelta(days=1)
        start_of_last = end_of_last.replace(day=1)
        att_qs = att_qs.filter(date__gte=start_of_last, date__lte=end_of_last)
    else:
        att_qs = att_qs.filter(date__gte=today - timedelta(days=7))

    att_qs = att_qs.order_by('-date')

    att_list = []
    for a in att_qs:
        if a.working_hours:
            total_secs = int(a.working_hours.total_seconds())
            h = total_secs // 3600
            m = (total_secs % 3600) // 60
            a.formatted_hours = f'{h}h {m:02d}m'
        else:
            a.formatted_hours = '--'
        att_list.append(a)

    present_count = sum(1 for a in att_list if a.status == Attendance.Status.PRESENT)
    absent_count = sum(1 for a in att_list if a.status == Attendance.Status.ABSENT)
    late_count = sum(1 for a in att_list if a.status == Attendance.Status.LATE)
    total = present_count + absent_count + late_count
    att_pct = f'{round(present_count / total * 100)}%' if total else '0%'

    emg_qs = EmergencyAlert.objects.filter(staff=request.user)
    if emg_status:
        emg_qs = emg_qs.filter(status=emg_status)
    emg_qs = emg_qs.order_by('-created_at')

    ctx.update({
        'attendance_records': att_list,
        'present_count': present_count,
        'absent_count': absent_count,
        'late_count': late_count,
        'attendance_pct': att_pct,
        'emergency_records': emg_qs,
        'selected_att_filter': att_filter,
        'selected_emg_status': emg_status,
    })

    return render(request, 'staff/history.html', ctx)


@login_required
def location_change_request(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    user = request.user
    if user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({'success': False, 'error': 'Only staff members can submit location change requests.'})

    try:
        profile = StaffProfile.objects.select_related('assigned_center').get(user=user)
    except StaffProfile.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Staff profile not found.'})

    center = profile.assigned_center
    if not center:
        return JsonResponse({'success': False, 'error': 'You are not assigned to any center.'})

    if LocationChangeRequest.objects.filter(teacher=user, status='Pending').exists():
        return JsonResponse({'success': False, 'error': 'You already have a pending location change request.'})

    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid request body.'})

    reason = body.get('reason', '').strip()
    if not reason:
        return JsonResponse({'success': False, 'error': 'Reason is required.'})

    req = LocationChangeRequest.objects.create(
        teacher=user,
        center=center,
        reason=reason,
        current_latitude=center.latitude,
        current_longitude=center.longitude,
    )

    Notification.objects.create(
        staff=user,
        notification_type=Notification.Type.INFO,
        message=f'New location change request from {user.full_name}.',
    )

    logger.info(
        'Location change request created — teacher=%s, center=%s, request_id=%s',
        user.username, center.center_name, req.id
    )

    return JsonResponse({
        'success': True,
        'message': 'Your location change request has been submitted successfully.',
        'request_id': req.id,
    })


@login_required
def ai_assistant_api(request):
    if request.method != 'POST':
        return JsonResponse({
            'success': False,
            'answer': 'Method not allowed.',
        }, status=405)

    if request.user.role not in ('Field Staff', 'Teacher'):
        return JsonResponse({
            'success': False,
            'answer': 'You are not authorized to use the AI Teacher Assistant.',
        }, status=403)

    try:
        data = json.loads(request.body or b'')
    except json.JSONDecodeError:
        data = {}

    question = (data.get('question') or '').strip() if isinstance(data, dict) else ''
    if not question:
        return JsonResponse({
            'success': False,
            'answer': 'Please enter a question first.',
        }, status=400)

    try:
        result = process_teacher_question(request.user, question)
        return JsonResponse(result)
    except Exception:
        logger.exception('AI Teacher Assistant failed for user %s', request.user.id)
        return JsonResponse({
            'success': False,
            'answer': 'Sorry, something went wrong. Please try again.',
        }, status=500)


@login_required
def admin_ai_api(request):
    if request.method != 'POST':
        return JsonResponse({
            'success': False,
            'answer': 'Method not allowed.',
        }, status=405)

    if request.user.role != 'Admin':
        return JsonResponse({
            'success': False,
            'answer': 'You are not authorized to use the Admin AI Assistant.',
        }, status=403)

    try:
        data = json.loads(request.body or b'')
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'answer': 'Invalid request body.',
        }, status=400)

    if not isinstance(data, dict):
        return JsonResponse({
            'success': False,
            'answer': 'Invalid request body.',
        }, status=400)

    question = data.get('question')
    if not isinstance(question, str) or not question.strip():
        return JsonResponse({
            'success': False,
            'answer': 'Please enter a question first.',
        }, status=400)

    try:
        result = process_admin_request(question)
    except Exception:
        logger.exception('Admin AI Assistant failed for user %s', request.user.id)
        return JsonResponse({
            'success': False,
            'answer': 'Sorry, something went wrong. Please try again.',
        }, status=500)

    if result.get('classification') == 'SERVICE_UNAVAILABLE':
        return JsonResponse({
            'success': False,
            'answer': result.get('answer', 'Sorry, something went wrong. Please try again.'),
        }, status=500)

    return JsonResponse({'success': True, **result})
