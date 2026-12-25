from django.core.cache import cache
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .models import DailyLeaderboard
from .serializers import DailyLeaderboardSerializer
from exams.models import Exam, ExamAttempt
from datetime import date


def update_leaderboard(exam):
    attempts = (
        ExamAttempt.objects
        .filter(exam=exam)
        .exclude(status='not_started')
        .select_related('user')
        .prefetch_related('section_attempts__section')
    )

    attempt_list = []
    for att in attempts:
        time_taken = 0
        if att.started_at and att.submitted_at:
            time_taken = int((att.submitted_at - att.started_at).total_seconds())

        arithmetic = 0
        verbal = 0
        reasoning = 0
        coding = 0

        for sa in att.section_attempts.all():
            stype = sa.section.section_type.lower()
            if stype == 'arithmetic':
                arithmetic = sa.score
            elif stype == 'verbal':
                verbal = sa.score
            elif stype == 'reasoning':
                reasoning = sa.score
            elif stype == 'coding':
                coding = sa.score

        attempt_list.append({
            'user': att.user,
            'total_score': att.total_score,
            'time_taken': time_taken,
            'arithmetic': arithmetic,
            'verbal': verbal,
            'reasoning': reasoning,
            'coding': coding,
        })

    attempt_list.sort(key=lambda x: (-x['total_score'], x['time_taken']))

    existing = {
        entry.user_id: entry
        for entry in DailyLeaderboard.objects.filter(exam=exam)
    }
    to_create = []
    to_update = []

    for i, data in enumerate(attempt_list):
        uid = data['user'].id
        if uid in existing:
            obj = existing[uid]
            obj.rank = i + 1
            obj.total_score = data['total_score']
            obj.time_taken_seconds = data['time_taken']
            obj.arithmetic_score = data['arithmetic']
            obj.verbal_score = data['verbal']
            obj.reasoning_score = data['reasoning']
            obj.coding_score = data['coding']
            to_update.append(obj)
        else:
            to_create.append(DailyLeaderboard(
                exam=exam,
                user=data['user'],
                rank=i + 1,
                total_score=data['total_score'],
                time_taken_seconds=data['time_taken'],
                arithmetic_score=data['arithmetic'],
                verbal_score=data['verbal'],
                reasoning_score=data['reasoning'],
                coding_score=data['coding'],
            ))

    with transaction.atomic():
        if to_create:
            DailyLeaderboard.objects.bulk_create(to_create, ignore_conflicts=True)
        if to_update:
            DailyLeaderboard.objects.bulk_update(
                to_update,
                ['rank', 'total_score', 'time_taken_seconds', 'arithmetic_score', 'verbal_score', 'reasoning_score', 'coding_score'],
            )

    cache.delete(f'lb_daily_{exam.id}')


class DailyLeaderboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        exam_id = request.query_params.get('exam_id')
        if exam_id:
            try:
                exam = Exam.objects.get(id=exam_id)
            except Exam.DoesNotExist:
                return Response({'error': 'Exam not found'}, status=404)
        else:
            exam = Exam.objects.filter(date=date.today()).first() or Exam.objects.order_by('-date').first()
            if not exam:
                return Response([])

        cache_key = f'lb_daily_{exam.id}'
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            return Response(cached_data)

        lb_qs = DailyLeaderboard.objects.filter(exam=exam).select_related('user').order_by('rank')
        if not lb_qs.exists():
            update_leaderboard(exam)
            lb_qs = DailyLeaderboard.objects.filter(exam=exam).select_related('user').order_by('rank')

        data = DailyLeaderboardSerializer(lb_qs, many=True).data
        cache.set(cache_key, data, timeout=30)
        return Response(data)

class WeeklyLeaderboardView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        from datetime import date, timedelta
        from django.db.models import Sum, Avg, Count
        from authentication.models import User
        
        week_ago = date.today() - timedelta(days=7)
        entries = DailyLeaderboard.objects.filter(exam__date__gte=week_ago).values('user').annotate(
            total=Sum('total_score'),
            exams=Count('id'),
            avg_score=Avg('total_score')
        ).order_by('-total')
        
        result = []
        for i, entry in enumerate(entries):
            user = User.objects.get(id=entry['user'])
            result.append({
                'rank': i + 1,
                'username': user.username,
                'display_name': user.display_name or user.username,
                'total_score': entry['total'],
                'exams_taken': entry['exams'],
                'avg_score': round(entry['avg_score'], 1)
            })
        return Response(result)

class MonthlyLeaderboardView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        from datetime import date, timedelta
        from django.db.models import Sum, Avg, Count
        from authentication.models import User
        
        month_ago = date.today() - timedelta(days=30)
        entries = DailyLeaderboard.objects.filter(exam__date__gte=month_ago).values('user').annotate(
            total=Sum('total_score'),
            exams=Count('id'),
            avg_score=Avg('total_score')
        ).order_by('-total')
        
        result = []
        for i, entry in enumerate(entries):
            user = User.objects.get(id=entry['user'])
            result.append({
                'rank': i + 1,
                'username': user.username,
                'display_name': user.display_name or user.username,
                'total_score': entry['total'],
                'exams_taken': entry['exams'],
                'avg_score': round(entry['avg_score'], 1)
            })
        return Response(result)

class OverallLeaderboardView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        from django.db.models import Sum, Avg, Count
        from authentication.models import User
        
        entries = DailyLeaderboard.objects.values('user').annotate(
            total=Sum('total_score'),
            exams=Count('id'),
            avg_score=Avg('total_score')
        ).order_by('-total')
        
        result = []
        for i, entry in enumerate(entries):
            user = User.objects.get(id=entry['user'])
            result.append({
                'rank': i + 1,
                'username': user.username,
                'display_name': user.display_name or user.username,
                'total_score': entry['total'],
                'exams_taken': entry['exams'],
                'avg_score': round(entry['avg_score'], 1)
            })
        return Response(result)
