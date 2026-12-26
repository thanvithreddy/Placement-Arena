from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from .models import Exam, ExamSection, ExamAttempt, SectionAttempt
from .serializers import ExamSerializer, ExamAttemptSerializer, SectionAttemptSerializer
from datetime import date
from django.utils import timezone

class TodayExamView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        exams = list(
            Exam.objects.filter(date=date.today(), status='active')
            .prefetch_related('sections')
            .order_by('id')
        )
        attempts_map = {
            a.exam_id: a
            for a in ExamAttempt.objects.filter(user=request.user, exam__in=exams)
        }
        exams_payload = [
            {
                'exam': ExamSerializer(ex).data,
                'attempt': ExamAttemptSerializer(attempts_map[ex.id]).data if ex.id in attempts_map else None,
            }
            for ex in exams
        ]
        first = exams_payload[0] if exams_payload else {'exam': None, 'attempt': None}
        data = {
            'exam': first['exam'],
            'attempt': first['attempt'],
            'exams': exams_payload,
            'message': f'{len(exams_payload)} active exam(s) today' if exams_payload else 'No active exam today',
        }
        return Response(data, status=status.HTTP_200_OK)

class ExamDetailView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request, id):
        try:
            exam = Exam.objects.get(id=id)
            return Response(ExamSerializer(exam).data)
        except Exam.DoesNotExist:
            return Response({'error': 'Exam not found'}, status=status.HTTP_404_NOT_FOUND)

def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip or '127.0.0.1'

class StartExamView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request, id):
        try:
            exam = Exam.objects.get(id=id)
        except Exam.DoesNotExist:
            return Response({'error': 'Exam not found'}, status=status.HTTP_404_NOT_FOUND)
            
        force_reset = str(request.data.get('reset', '')).lower() in ['true', '1'] or str(request.query_params.get('reset', '')).lower() in ['true', '1']
        attempt = ExamAttempt.objects.filter(user=request.user, exam=exam).first()
        client_ip = get_client_ip(request)
        
        if not attempt:
            attempt = ExamAttempt.objects.create(
                user=request.user,
                exam=exam,
                status='in_progress',
                started_at=timezone.now(),
                ip_address=client_ip
            )
            SectionAttempt.objects.bulk_create([
                SectionAttempt(exam_attempt=attempt, section=section, status='not_started')
                for section in exam.sections.all().order_by('order')
            ])
        else:
            attempt.ip_address = client_ip
            if force_reset:
                if (attempt.status == 'completed' or attempt.violations_count > 0) and not request.user.is_any_admin():
                    return Response(
                        {'error': 'Completed or flagged exam attempts cannot be reset.'},
                        status=status.HTTP_403_FORBIDDEN
                    )
                attempt.section_attempts.all().delete()
                attempt.status = 'in_progress'
                attempt.started_at = timezone.now()
                attempt.submitted_at = None
                attempt.total_score = 0
                attempt.violations_count = 0

                SectionAttempt.objects.bulk_create([
                    SectionAttempt(exam_attempt=attempt, section=section, status='not_started')
                    for section in exam.sections.all().order_by('order')
                ])
            attempt.save()

        return Response(ExamAttemptSerializer(attempt).data, status=status.HTTP_200_OK)

class StartSectionView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request, section_id):
        try:
            section_attempt = SectionAttempt.objects.get(
                id=section_id, 
                exam_attempt__user=request.user
            )
        except SectionAttempt.DoesNotExist:
            return Response({'error': 'Section attempt not found'}, status=status.HTTP_404_NOT_FOUND)
            
        if section_attempt.status == 'not_started':
            section_attempt.status = 'in_progress'
            section_attempt.started_at = timezone.now()
            section_attempt.save()
            
        from questions.models import Question, SectionQuestionAssignment
        from questions.serializers import QuestionSerializer

        if not section_attempt.question_assignments.exists():
            section = section_attempt.section
            section_type = section.section_type
            count = section.question_count
            
            # Fetch questions specifically assigned to section
            qs = list(Question.objects.filter(section=section, is_active=True))
            
            # Pull from question bank matching category case-insensitively
            bank_qs = list(Question.objects.filter(
                category__iexact=section_type,
                is_active=True
            ).exclude(id__in=[q.id for q in qs]))
            
            all_available = qs + bank_qs

            if all_available:
                import random
                seen_ids = set(
                    SectionQuestionAssignment.objects
                    .filter(section_attempt__exam_attempt__user=request.user)
                    .values_list('question_id', flat=True)
                )
                unseen = [q for q in all_available if q.id not in seen_ids]
                seen = [q for q in all_available if q.id in seen_ids]
                random.shuffle(unseen)
                random.shuffle(seen)
                ordered_pool = unseen + seen
                selected = ordered_pool[:count] if (count > 0 and len(ordered_pool) >= count) else ordered_pool

                SectionQuestionAssignment.objects.bulk_create(
                    [
                        SectionQuestionAssignment(
                            section_attempt=section_attempt,
                            question=q,
                            order=i + 1,
                        )
                        for i, q in enumerate(selected)
                    ],
                    ignore_conflicts=True,
                )

        # Get assigned questions for this section attempt
        assignments = section_attempt.question_assignments.select_related('question').order_by('order')
        if assignments.exists():
            questions = [a.question for a in assignments if a.question]
        else:
            # Fallback: get active questions matching section category case-insensitively
            questions = list(Question.objects.filter(category__iexact=section_attempt.section.section_type, is_active=True).order_by('order'))

        data = SectionAttemptSerializer(section_attempt).data
        data['questions'] = QuestionSerializer(questions, many=True).data
        return Response(data)


def finalize_exam_attempt(exam_attempt, is_auto_submitted=False):
    """
    Finalize an ExamAttempt: complete any unfinished sections, compute MCQ scores,
    sum total_score, update total_exams_taken, DailyStreak, leaderboard, and UserAnalytics.
    Safe to call from both SubmitSectionView and 5-strike auto-submit in LogViolationView.
    """
    if exam_attempt.status == 'completed':
        return

    now = timezone.now()
    all_sections = exam_attempt.section_attempts.all()

    for sa in all_sections:
        if sa.status != 'completed':
            sa.status = 'completed'
            sa.submitted_at = now
            if is_auto_submitted:
                sa.is_auto_submitted = True
            if sa.section.section_type != 'coding':
                sa.score = sum(a.marks_awarded for a in sa.answers.all() if a.is_correct)
            sa.save()

    exam_attempt.status = 'completed'
    exam_attempt.submitted_at = now
    exam_attempt.total_score = sum(s.score for s in all_sections)
    exam_attempt.save()

    # Update total_exams_taken counter
    from django.db.models import F
    exam_attempt.user.total_exams_taken = F('total_exams_taken') + 1
    exam_attempt.user.save(update_fields=['total_exams_taken'])
    exam_attempt.user.refresh_from_db()

    # Daily Streak
    from authentication.models import DailyStreak
    today = date.today()
    streak_obj, _ = DailyStreak.objects.get_or_create(user=exam_attempt.user)
    if streak_obj.last_exam_date == today:
        pass
    elif streak_obj.last_exam_date and (today - streak_obj.last_exam_date).days == 1:
        streak_obj.current_streak += 1
        streak_obj.longest_streak = max(streak_obj.longest_streak, streak_obj.current_streak)
    else:
        streak_obj.current_streak = 1
        streak_obj.longest_streak = max(streak_obj.longest_streak, 1)
    streak_obj.last_exam_date = today
    streak_obj.save()

    from leaderboard.views import update_leaderboard
    update_leaderboard(exam_attempt.exam)

    from analytics.models import UserAnalytics
    totals = {'arithmetic': [0, 0], 'verbal': [0, 0], 'reasoning': [0, 0]}
    for sa in all_sections:
        cat = sa.section.section_type.lower()
        if cat not in totals:
            totals[cat] = [0, 0]
        answers = sa.answers.all()
        totals[cat][1] += answers.count()
        totals[cat][0] += answers.filter(is_correct=True).count()

    def acc(correct, total):
        return round((correct / total * 100), 1) if total > 0 else 0.0

    weak = [k for k, v in totals.items() if v[1] > 0 and (v[0] / v[1]) < 0.6]

    UserAnalytics.objects.update_or_create(
        exam_attempt=exam_attempt,
        defaults={
            'user': exam_attempt.user,
            'arithmetic_accuracy': acc(*totals.get('arithmetic', [0, 0])),
            'verbal_accuracy': acc(*totals.get('verbal', [0, 0])),
            'reasoning_accuracy': acc(*totals.get('reasoning', [0, 0])),
            'coding_accuracy': 0.0,
            'weak_areas': weak
        }
    )


class SubmitSectionView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request, section_id):
        try:
            section_attempt = SectionAttempt.objects.get(
                id=section_id, 
                exam_attempt__user=request.user
            )
        except SectionAttempt.DoesNotExist:
            return Response({'error': 'Section attempt not found'}, status=status.HTTP_404_NOT_FOUND)
            
        section_attempt.status = 'completed'
        section_attempt.submitted_at = timezone.now()
        
        if section_attempt.section.section_type != 'coding':
            section_attempt.score = sum(a.marks_awarded for a in section_attempt.answers.all() if a.is_correct)
            
        section_attempt.save()
        
        exam_attempt = section_attempt.exam_attempt
        all_sections = exam_attempt.section_attempts.all()
        if all(s.status == 'completed' for s in all_sections):
            finalize_exam_attempt(exam_attempt, is_auto_submitted=False)
            
        return Response(SectionAttemptSerializer(section_attempt).data)

class ExamResultView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, exam_id):
        try:
            attempt = ExamAttempt.objects.get(exam_id=exam_id, user=request.user)
        except ExamAttempt.DoesNotExist:
            return Response({'error': 'Attempt not found'}, status=404)
        
        sections_data = []
        for sa in attempt.section_attempts.order_by('section__order'):
            answered = sa.answers.count()
            correct = sa.answers.filter(is_correct=True).count()
            sections_data.append({
                'section_type': sa.section.section_type,
                'order': sa.section.order,
                'duration_minutes': sa.section.duration_minutes,
                'max_score': sa.section.max_score,
                'question_count': sa.section.question_count,
                'score': sa.score,
                'answered': answered,
                'correct': correct,
                'status': sa.status,
                'is_auto_submitted': sa.is_auto_submitted,
            })
        
        # Get leaderboard rank
        from leaderboard.models import DailyLeaderboard
        lb_entry = DailyLeaderboard.objects.filter(exam_id=exam_id, user=request.user).first()
        rank = lb_entry.rank if lb_entry else None
        
        total_max_score = sum(sec['max_score'] for sec in sections_data)
        
        if attempt.status != 'completed':
            attempt.status = 'completed'
            if not attempt.submitted_at:
                attempt.submitted_at = timezone.now()
            attempt.total_score = sum(sec['score'] for sec in sections_data)
            attempt.save(update_fields=['status', 'submitted_at', 'total_score'])

        time_taken = None
        if attempt.started_at and attempt.submitted_at:
            time_taken = int((attempt.submitted_at - attempt.started_at).total_seconds())

        return Response({
            'exam_id': exam_id,
            'exam_title': attempt.exam.title,
            'status': attempt.status,
            'total_score': attempt.total_score,
            'total_max_score': total_max_score,
            'rank': rank,
            'time_taken_seconds': time_taken,
            'sections': sections_data
        })


class ExamReviewView(APIView):
    """
    GET /api/exams/{id}/review/
    Returns full question-by-question review (right/wrong options, user selected options, explanations)
    for completed exam attempts.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, exam_id):
        try:
            attempt = ExamAttempt.objects.get(exam_id=exam_id, user=request.user)
        except ExamAttempt.DoesNotExist:
            return Response({'error': 'Attempt not found'}, status=status.HTTP_404_NOT_FOUND)

        sections_review = []
        for sa in attempt.section_attempts.order_by('section__order'):
            sec = sa.section

            if sec.section_type == 'coding':
                from coding.models import CodingSubmission, CodingProblem
                problems_data = []
                coding_problems = list(sec.coding_problems.all())
                if not coding_problems:
                    coding_problems = list(CodingProblem.objects.all())

                for cp in coding_problems:
                    sub = CodingSubmission.objects.filter(user=request.user, problem=cp).order_by('-submitted_at').first()
                    problems_data.append({
                        'problem_id': cp.id,
                        'title': cp.title,
                        'statement': cp.statement,
                        'max_score': cp.max_score,
                        'submitted_code': sub.code if (sub and sub.code) else 'No code submitted',
                        'score': sub.score if sub else 0,
                        'passed_sample': sub.passed_sample if sub else 0,
                        'total_sample': sub.total_sample if sub else 0,
                        'passed_hidden': sub.passed_hidden if sub else 0,
                        'total_hidden': sub.total_hidden if sub else 0,
                        'status': sub.status if sub else 'not_submitted'
                    })

                sections_review.append({
                    'section_type': 'coding',
                    'order': sec.order,
                    'score': sa.score,
                    'max_score': sec.max_score,
                    'problems': problems_data
                })

            else:
                from questions.models import Question
                # 1. Assigned questions for candidate's section attempt
                assignments = sa.question_assignments.select_related('question').order_by('order')
                if assignments.exists():
                    questions = [a.question for a in assignments if a.question]
                else:
                    # 2. Questions answered by candidate
                    ans_q_ids = sa.answers.values_list('question_id', flat=True)
                    if ans_q_ids.exists():
                        questions = list(Question.objects.filter(id__in=ans_q_ids, is_active=True).order_by('order'))
                    else:
                        # 3. Direct section assignment or category fallback
                        questions = list(sec.questions.filter(is_active=True).order_by('order'))
                        if not questions:
                            questions = list(Question.objects.filter(category__iexact=sec.section_type, is_active=True).order_by('order'))

                # Build lookup of user's saved answers
                user_answers = {
                    ans.question_id: ans
                    for ans in sa.answers.all()
                }

                questions_data = []
                for q in questions:
                    ans = user_answers.get(q.id)
                    user_option_id = ans.selected_option.id if (ans and ans.selected_option) else None
                    is_correct = ans.is_correct if ans else False

                    options_data = []
                    correct_option_text = ""
                    selected_option_text = "Not Answered"

                    for opt in q.options.all():
                        options_data.append({
                            'id': opt.id,
                            'text': opt.text,
                            'is_correct': opt.is_correct
                        })
                        if opt.is_correct:
                            correct_option_text = opt.text
                        if user_option_id == opt.id:
                            selected_option_text = opt.text

                    questions_data.append({
                        'question_id': q.id,
                        'text': q.text,
                        'marks': q.marks,
                        'explanation': q.explanation or "No detailed explanation provided for this question.",
                        'options': options_data,
                        'user_option_id': user_option_id,
                        'user_option_text': selected_option_text,
                        'correct_option_text': correct_option_text,
                        'is_correct': is_correct,
                        'status': 'correct' if is_correct else ('wrong' if user_option_id else 'unanswered')
                    })

                sections_review.append({
                    'section_type': sec.section_type,
                    'order': sec.order,
                    'score': sa.score,
                    'max_score': sec.max_score,
                    'questions': questions_data
                })

        return Response({
            'expired': False,
            'exam_title': attempt.exam.title,
            'sections': sections_review
        })


class AdminExamListView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        if not request.user.is_admin_user():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        exams = Exam.objects.all().order_by('-date', '-id')
        return Response(ExamSerializer(exams, many=True).data)
        
    def post(self, request):
        if not request.user.is_admin_user():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)

        title = request.data.get('title')
        date_val = request.data.get('date') or date.today()
        status_val = request.data.get('status', 'active')
        sections_data = request.data.get('sections', [])

        if not title:
            return Response({'error': 'Exam title is required'}, status=status.HTTP_400_BAD_REQUEST)

        # Deactivate any existing active exam for the same date if status is active
        if status_val == 'active':
            Exam.objects.filter(date=date_val, status='active').update(status='completed')

        exam = Exam.objects.create(
            title=title,
            date=date_val,
            status=status_val,
            created_by=request.user
        )

        # Create sections if provided, or default 3 sections (no coding)
        if sections_data:
            for s in sections_data:
                ExamSection.objects.create(
                    exam=exam,
                    section_type=s.get('section_type'),
                    order=s.get('order', 1),
                    duration_minutes=s.get('duration_minutes', 20),
                    max_score=s.get('max_score', 20),
                    question_count=s.get('question_count', 20)
                )
        else:
            default_sections = [
                {'section_type': 'arithmetic', 'order': 1, 'duration_minutes': 20, 'max_score': 20, 'question_count': 20},
                {'section_type': 'verbal',     'order': 2, 'duration_minutes': 20, 'max_score': 20, 'question_count': 20},
                {'section_type': 'reasoning',  'order': 3, 'duration_minutes': 20, 'max_score': 20, 'question_count': 20},
            ]
            for s in default_sections:
                ExamSection.objects.create(exam=exam, **s)

        return Response(ExamSerializer(exam).data, status=status.HTTP_201_CREATED)

class AdminExamDetailView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get_object(self, id):
        try:
            return Exam.objects.get(id=id)
        except Exam.DoesNotExist:
            return None
            
    def get(self, request, id):
        if not request.user.is_admin_user():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        exam = self.get_object(id)
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(ExamSerializer(exam).data)
        
    def put(self, request, id):
        if not request.user.is_admin_user():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        exam = self.get_object(id)
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = ExamSerializer(exam, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
    def delete(self, request, id):
        if not request.user.is_admin_user():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        exam = self.get_object(id)
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        exam.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CreateTodayExamView(APIView):
    """
    POST /api/admin-panel/exams/create-today/
    Creates an exam for today with all 4 standard sections.
    Returns existing exam if one already exists for today.
    """
    permission_classes = [IsAuthenticated]

    SECTION_DEFAULTS = [
        {'section_type': 'arithmetic', 'order': 1, 'duration_minutes': 20, 'max_score': 20, 'question_count': 20},
        {'section_type': 'verbal',     'order': 2, 'duration_minutes': 20, 'max_score': 20, 'question_count': 20},
        {'section_type': 'reasoning',  'order': 3, 'duration_minutes': 20, 'max_score': 20, 'question_count': 20},
    ]

    def post(self, request):
        if not request.user.is_admin_user():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)

        today = date.today()
        existing = Exam.objects.filter(date=today).first()
        if existing:
            return Response(
                {**ExamSerializer(existing).data, 'already_existed': True},
                status=status.HTTP_200_OK
            )

        title = request.data.get('title') or f'Daily Practice — {today.strftime("%d %b %Y")}'

        exam = Exam.objects.create(
            title=title,
            date=today,
            status='active',
            created_by=request.user,
            description=f'Placement practice exam for {today.strftime("%d %B %Y")}.'
        )

        for section_data in self.SECTION_DEFAULTS:
            ExamSection.objects.create(exam=exam, **section_data)

        return Response(ExamSerializer(exam).data, status=status.HTTP_201_CREATED)


class AdminAttemptListView(APIView):
    """
    GET /api/admin-panel/attempts/
    Returns all candidate exam attempts with user details, scores, violations, status, and section breakdowns.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_any_admin():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)

        if request.user.is_super_admin():
            attempts = ExamAttempt.objects.select_related('user', 'user__institution', 'exam').all().order_by('-started_at')
        else:
            attempts = ExamAttempt.objects.select_related('user', 'user__institution', 'exam').filter(
                user__institution=request.user.institution
            ).order_by('-started_at')
        result = []
        for att in attempts:
            sections_summary = []
            for sa in att.section_attempts.order_by('section__order'):
                sections_summary.append({
                    'section_type': sa.section.section_type,
                    'score': sa.score,
                    'max_score': sa.section.max_score,
                    'status': sa.status,
                    'is_auto_submitted': sa.is_auto_submitted
                })

            result.append({
                'attempt_id': att.id,
                'user_id': att.user.id,
                'username': att.user.username,
                'display_name': att.user.display_name or att.user.username,
                'college_id': att.user.institution.college_id if att.user.institution else None,
                'institution_name': att.user.institution.name if att.user.institution else 'Standalone',
                'department': att.user.department or '',
                'exam_id': att.exam.id,
                'exam_title': att.exam.title,
                'status': att.status,
                'total_score': att.total_score,
                'violations_count': att.violations_count,
                'ip_address': att.ip_address or '127.0.0.1',
                'started_at': att.started_at,
                'submitted_at': att.submitted_at,
                'sections': sections_summary
            })
        return Response(result)


class ResetDuplicateAttemptView(APIView):
    """
    POST /api/exams/attempts/{id}/reset-on-duplicate/
    Resets an active exam attempt when duplicate login is detected.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, id):
        try:
            attempt = ExamAttempt.objects.get(id=id, user=request.user)
            attempt.section_attempts.all().delete()
            attempt.status = 'not_started'
            attempt.started_at = None
            attempt.submitted_at = None
            attempt.total_score = 0
            attempt.violations_count = 0
            attempt.save()
            return Response({'message': 'Exam attempt progress reset due to duplicate login.'}, status=status.HTTP_200_OK)
        except ExamAttempt.DoesNotExist:
            return Response({'message': 'No attempt found to reset.'}, status=status.HTTP_200_OK)


class AdminAttemptDetailView(APIView):
    """
    DELETE /api/admin-panel/attempts/{id}/
    Selectively deletes a candidate exam submission attempt.
    """
    permission_classes = [IsAuthenticated]

    def delete(self, request, id):
        if not request.user.is_any_admin():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        try:
            attempt = ExamAttempt.objects.select_related('user').get(id=id)
            if request.user.is_inst_admin() and attempt.user.institution_id != request.user.institution_id:
                return Response({'error': 'You can only manage attempts from your own institution.'}, status=status.HTTP_403_FORBIDDEN)
            attempt.delete()
            return Response({'message': 'Attempt deleted successfully'}, status=status.HTTP_200_OK)
        except ExamAttempt.DoesNotExist:
            return Response({'error': 'Attempt not found'}, status=status.HTTP_404_NOT_FOUND)


class PurgeExamCountView(APIView):
    """
    POST /api/admin-panel/exams/{id}/reset-count/
    Resets question_count on all sections of an exam to match
    how many questions are actually uploaded for that category.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, id):
        if not request.user.is_admin_user():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        try:
            exam = Exam.objects.get(id=id)
        except Exam.DoesNotExist:
            return Response({'error': 'Exam not found'}, status=status.HTTP_404_NOT_FOUND)

        from questions.models import Question
        updated = []
        for section in exam.sections.all():
            actual_count = Question.objects.filter(
                category__iexact=section.section_type,
                is_active=True
            ).count()
            section.question_count = actual_count
            section.max_score = actual_count   # 1 mark each
            section.save()
            updated.append({'section': section.section_type, 'count': actual_count})

        return Response({'updated': updated, 'message': 'Section question counts synced from live question bank.'})
