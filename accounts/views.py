import json

from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import authenticate, login

from .models import CustomUser
from staff.models import StaffProfile
from admin_panel.models import Notification


def login_view(request):
    if request.method == 'POST':
        identifier = request.POST.get('identifier', '').strip()
        password = request.POST.get('password', '').strip()

        user = authenticate(request, username=identifier, password=password)

        if user is not None:
            login(request, user)
            role = user.role

            if role == 'Admin':
                request.session['user_role'] = 'admin'
                return redirect('admin_dashboard')
            elif role in ('Field Staff', 'Teacher'):
                request.session['user_role'] = 'staff'
                return redirect('staff_home')
            else:
                request.session['user_role'] = 'staff'
                return redirect('staff_home')

        messages.error(request, 'Invalid Username or Password')

    return render(request, 'accounts/login.html')


def verify_identity(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    try:
        data = json.loads(request.body)
        username = data.get('username', '').strip()
        cnic = data.get('cnic', '').strip()
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'success': False, 'error': 'Invalid request data.'})

    if not username or not cnic:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    try:
        user = CustomUser.objects.get(username=username, role='Field Staff')
    except CustomUser.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    try:
        profile = user.staff_profile
    except StaffProfile.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    if profile.cnic != cnic:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    return JsonResponse({'success': True, 'message': 'Identity verified successfully.'})


def reset_password(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'})

    try:
        data = json.loads(request.body)
        username = data.get('username', '').strip()
        cnic = data.get('cnic', '').strip()
        new_password = data.get('new_password', '')
        confirm_password = data.get('confirm_password', '')
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'success': False, 'error': 'Invalid request data.'})

    if not username or not cnic:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    try:
        user = CustomUser.objects.get(username=username, role='Field Staff')
    except CustomUser.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    try:
        profile = user.staff_profile
    except StaffProfile.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    if profile.cnic != cnic:
        return JsonResponse({'success': False, 'error': 'Invalid Username or CNIC.'})

    if not new_password:
        return JsonResponse({'success': False, 'error': 'New password is required.'})

    if not confirm_password:
        return JsonResponse({'success': False, 'error': 'Please confirm your new password.'})

    if new_password != confirm_password:
        return JsonResponse({'success': False, 'error': 'Passwords do not match.'})

    if len(new_password) < 8:
        return JsonResponse({'success': False, 'error': 'Password must contain at least 8 characters.'})

    try:
        user.set_password(new_password)
        user.save()
    except Exception:
        return JsonResponse({'success': False, 'error': 'Unable to reset password. Please try again.'})

    Notification.objects.create(
        staff=user,
        notification_type=Notification.Type.PASSWORD_CHANGED,
        message=f'Field Staff "{user.full_name}" (Username: {user.username}) has changed their account password.',
    )

    return JsonResponse({'success': True, 'message': 'Password changed successfully.'})


def logout_view(request):
    from django.contrib.auth import logout
    logout(request)
    request.session.flush()
    return redirect('login')
