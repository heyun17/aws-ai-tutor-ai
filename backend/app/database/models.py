import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from pgvector.sqlalchemy import Vector

from app.database.base import Base

class Courses(Base):
    __tablename__ = 'courses'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    code = sa.Column(sa.Text(), unique=True, nullable=False)
    title = sa.Column(sa.Text(), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)

class CourseInstructors(Base):
    __tablename__ = 'course_instructors'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    course_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('courses.id'), nullable=False)
    instructor_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('course_id', 'instructor_id'),
    )

class Units(Base):
    __tablename__ = 'units'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    course_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('courses.id'), nullable=False)
    code = sa.Column(sa.Text(), nullable=False)
    title = sa.Column(sa.Text(), nullable=False)
    summary = sa.Column(sa.Text(), nullable=True)
    sort_order = sa.Column(sa.Integer(), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('course_id', 'code'),
        sa.UniqueConstraint('course_id', 'sort_order'),
    )

class Sections(Base):
    __tablename__ = 'sections'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    unit_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('units.id'), nullable=False)
    code = sa.Column(sa.Text(), nullable=False)
    title = sa.Column(sa.Text(), nullable=False)
    sort_order = sa.Column(sa.Integer(), nullable=False)
    body_markdown = sa.Column(sa.Text(), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('unit_id', 'code'),
        sa.UniqueConstraint('unit_id', 'sort_order'),
        sa.UniqueConstraint('unit_id', 'id'),
    )

class LearningProgress(Base):
    __tablename__ = 'learning_progress'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False)
    unit_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('units.id'), nullable=False)
    section_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    started_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    completed_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.ForeignKeyConstraint(['unit_id', 'section_id'], ['sections.unit_id', 'sections.id']),
        sa.UniqueConstraint('user_id', 'unit_id', 'section_id', postgresql_nulls_not_distinct=True),
    )

class LearningHistory(Base):
    __tablename__ = 'learning_history'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    progress_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('learning_progress.id'), nullable=False)
    event_type = sa.Column(sa.Text(), nullable=False)
    occurred_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.Index('progress_history', 'progress_id', 'occurred_at'),
    )

class Questions(Base):
    __tablename__ = 'questions'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    course_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('courses.id'), nullable=False)
    unit_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('units.id'), nullable=True)
    code = sa.Column(sa.Text(), nullable=True)
    source_type = sa.Column(sa.Text(), sa.CheckConstraint("source_type IN ('manual','ai_generated')"), nullable=False)
    kind = sa.Column(sa.Text(), sa.CheckConstraint("kind IN ('mcq','essay')"), nullable=False)
    difficulty = sa.Column(sa.Text(), nullable=True)
    stem = sa.Column(sa.Text(), nullable=False)
    choices = sa.Column(pg.JSONB(), nullable=True)
    answer_key = sa.Column(pg.JSONB(), nullable=True)
    explanation = sa.Column(sa.Text(), nullable=True)
    model_answer = sa.Column(sa.Text(), nullable=True)
    max_score = sa.Column(sa.Numeric(), sa.CheckConstraint('max_score>0'), nullable=True)
    request_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('course_id', 'code'),
    )

class QuestionContents(Base):
    __tablename__ = 'question_contents'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    question_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('questions.id'), nullable=False)
    section_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('sections.id'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('question_id', 'section_id'),
        sa.Index('by_section', 'section_id'),
    )

class GradingCriteria(Base):
    __tablename__ = 'grading_criteria'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    question_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('questions.id'), nullable=False)
    code = sa.Column(sa.Text(), nullable=False)
    points = sa.Column(sa.Numeric(), sa.CheckConstraint('points>0'), nullable=False)
    description = sa.Column(sa.Text(), nullable=False)
    accepted = sa.Column(sa.Text(), nullable=True)
    not_accepted = sa.Column(sa.Text(), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('question_id', 'code'),
    )

class ExamSessions(Base):
    __tablename__ = 'exam_sessions'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False)
    course_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('courses.id'), nullable=False)
    status = sa.Column(sa.Text(), nullable=False)
    started_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    ended_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    expires_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.CheckConstraint('ended_at>=started_at'),
        sa.UniqueConstraint('id', 'user_id'),
        sa.Index('by_learner', 'user_id', 'started_at'),
    )

class ExamQuestions(Base):
    __tablename__ = 'exam_questions'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False)
    exam_session_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    question_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('questions.id'), nullable=False)
    position = sa.Column(sa.Integer(), nullable=True)
    max_score = sa.Column(sa.Numeric(), sa.CheckConstraint('max_score>0'), nullable=False)
    snapshot = sa.Column(pg.JSONB(), nullable=False)
    issued_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.ForeignKeyConstraint(['exam_session_id', 'user_id'], ['exam_sessions.id', 'exam_sessions.user_id']),
        sa.UniqueConstraint('exam_session_id', 'position'),
        sa.CheckConstraint("jsonb_typeof(snapshot)='object' AND snapshot ? 'stem'"),
    )

class Answers(Base):
    __tablename__ = 'answers'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    exam_question_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('exam_questions.id'), nullable=False)
    response = sa.Column(pg.JSONB(), nullable=True)
    submitted_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    request_id = sa.Column(pg.UUID(as_uuid=True), unique=True, nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.Index('submitted_answers', 'exam_question_id'),
    )

class Models(Base):
    __tablename__ = 'models'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    provider = sa.Column(sa.Text(), nullable=False)
    model_id = sa.Column(sa.Text(), nullable=False)
    alias = sa.Column(sa.Text(), unique=True, nullable=False)
    input_per_million = sa.Column(sa.Numeric(), sa.CheckConstraint('input_per_million>=0'), nullable=True)
    output_per_million = sa.Column(sa.Numeric(), sa.CheckConstraint('output_per_million>=0'), nullable=True)
    dimensions = sa.Column(sa.Integer(), sa.CheckConstraint('dimensions>0'), nullable=True)
    active = sa.Column(sa.Boolean(), server_default=sa.text('true'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)

class ModelSettings(Base):
    __tablename__ = 'model_settings'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    feature = sa.Column(sa.Text(), unique=True, nullable=False)
    model_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('models.id'), nullable=False)
    version = sa.Column(sa.Integer(), server_default=sa.text('1'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)

class UsageLimits(Base):
    __tablename__ = 'usage_limits'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True)
    scope = sa.Column(sa.Text(), nullable=False)
    token_limit = sa.Column(sa.BigInteger(), sa.CheckConstraint('token_limit>=0'), nullable=True)
    budget_usd = sa.Column(sa.Numeric(), sa.CheckConstraint('budget_usd>=0'), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('user_id', 'scope', postgresql_nulls_not_distinct=True),
        sa.CheckConstraint('token_limit IS NOT NULL OR budget_usd IS NOT NULL'),
    )

class Documents(Base):
    __tablename__ = 'documents'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    unit_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('units.id'), nullable=False)
    code = sa.Column(sa.Text(), unique=True, nullable=False)
    version = sa.Column(sa.Integer(), sa.CheckConstraint('version>0'), nullable=False)
    title = sa.Column(sa.Text(), nullable=False)
    object_key = sa.Column(sa.Text(), nullable=False)
    source_url = sa.Column(sa.Text(), nullable=True)
    status = sa.Column(sa.Text(), sa.CheckConstraint("status IN ('pending','processing','ready','failed')"), server_default=sa.text("'pending'"), nullable=False)
    error_message = sa.Column(sa.Text(), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('unit_id'),
        sa.UniqueConstraint('id', 'unit_id', 'version'),
    )

class DocumentChunks(Base):
    __tablename__ = 'document_chunks'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    document_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    unit_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('units.id'), nullable=False)
    version = sa.Column(sa.Integer(), nullable=False)
    chunk_index = sa.Column(sa.Integer(), sa.CheckConstraint('chunk_index>=0'), nullable=False)
    section_code = sa.Column(sa.Text(), nullable=True)
    body = sa.Column(sa.Text(), nullable=False)
    source = sa.Column(sa.Text(), nullable=False)
    page_no = sa.Column(sa.Integer(), nullable=True)
    model_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('models.id'), nullable=False)
    embedding = sa.Column(Vector(), nullable=False)
    dimensions = sa.Column(sa.Integer(), sa.Computed('vector_dims(embedding)', persisted=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('document_id', 'version', 'chunk_index'),
        sa.ForeignKeyConstraint(['document_id', 'unit_id', 'version'], ['documents.id', 'documents.unit_id', 'documents.version']),
        sa.ForeignKeyConstraint(['unit_id', 'section_code'], ['sections.unit_id', 'sections.code']),
    )

class ChatSessions(Base):
    __tablename__ = 'chat_sessions'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False)
    unit_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('units.id'), nullable=False)
    section_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.ForeignKeyConstraint(['unit_id', 'section_id'], ['sections.unit_id', 'sections.id']),
        sa.Index('chat_owner', 'user_id', 'unit_id'),
    )

class ChatMessages(Base):
    __tablename__ = 'chat_messages'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    thread_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('chat_sessions.id'), nullable=False)
    request_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    trace_id = sa.Column(sa.Text(), nullable=False)
    exam_session_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('exam_sessions.id'), nullable=True)
    speaker = sa.Column(sa.Text(), nullable=False)
    body = sa.Column(sa.Text(), nullable=False)
    sources = sa.Column(pg.JSONB(), nullable=True)
    diagram = sa.Column(pg.JSONB(), nullable=True)
    blocked = sa.Column(sa.Boolean(), server_default=sa.text('false'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.Index('chat_order', 'thread_id', 'created_at'),
    )

class MessageFeedback(Base):
    __tablename__ = 'message_feedback'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    message_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('chat_messages.id'), nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False)
    positive = sa.Column(sa.Boolean(), nullable=False)
    reason = sa.Column(sa.Text(), nullable=True)
    comment_text = sa.Column(sa.Text(), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('message_id', 'user_id'),
    )

class RetrievalLogs(Base):
    __tablename__ = 'retrieval_logs'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    request_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    search_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    message_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('chat_messages.id'), nullable=True)
    chunk_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('document_chunks.id', ondelete="SET NULL"), nullable=True)
    source_snapshot = sa.Column(pg.JSONB(), nullable=False)
    similarity = sa.Column(pg.DOUBLE_PRECISION(), nullable=True)
    rank_no = sa.Column(sa.Integer(), sa.CheckConstraint('rank_no>0'), nullable=False)
    used = sa.Column(sa.Boolean(), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('search_id', 'rank_no'),
        sa.Index('search_request', 'request_id'),
    )

class HarnessRules(Base):
    __tablename__ = 'harness_rules'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    code = sa.Column(sa.Text(), unique=True, nullable=False)
    reason = sa.Column(sa.Text(), nullable=False)
    config = sa.Column(pg.JSONB(), nullable=False)
    enabled = sa.Column(sa.Boolean(), server_default=sa.text('true'), nullable=False)
    version = sa.Column(sa.Integer(), server_default=sa.text('1'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)

class HarnessEvents(Base):
    __tablename__ = 'harness_events'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    request_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    trace_id = sa.Column(sa.Text(), nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True)
    thread_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    exam_session_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('exam_sessions.id'), nullable=True)
    rule_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('harness_rules.id'), nullable=True)
    course_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('courses.id'), nullable=True)
    rule_code = sa.Column(sa.Text(), nullable=True)
    practice = sa.Column(sa.Boolean(), server_default=sa.text('false'), nullable=False)
    rule_version = sa.Column(sa.Integer(), nullable=True)
    stage = sa.Column(sa.Text(), nullable=False)
    blocked = sa.Column(sa.Boolean(), nullable=False)
    masked_input = sa.Column(sa.Text(), nullable=True)
    ai_verdict = sa.Column(sa.Text(), sa.CheckConstraint("ai_verdict IN ('violation','false_positive','defer')"), nullable=True)
    ai_reason = sa.Column(sa.Text(), nullable=True)
    test_case_code = sa.Column(sa.Text(), nullable=True)
    expected_label = sa.Column(sa.Text(), nullable=True)
    admin_alert = sa.Column(sa.Boolean(), server_default=sa.text('false'), nullable=False)
    approval_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey("approvals.id", use_alter=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.CheckConstraint('expected_label IS NULL OR test_case_code IS NOT NULL'),
        sa.Index('harness_trace', 'trace_id'),
        sa.Index('guardrail_repeat_idx', 'rule_code', 'created_at', postgresql_where=sa.text('approval_id IS NOT NULL')),
    )

class Appeals(Base):
    __tablename__ = 'appeals'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False)
    course_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('courses.id'), nullable=False)
    answer_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('answers.id'), nullable=True)
    event_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('harness_events.id'), nullable=True)
    reason = sa.Column(sa.Text(), nullable=False)
    request_id = sa.Column(pg.UUID(as_uuid=True), unique=True, nullable=False)
    trace_id = sa.Column(sa.Text(), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.CheckConstraint('num_nonnulls(answer_id,event_id)=1'),
        sa.UniqueConstraint('id', 'course_id'),
        sa.Index('learner_issues', 'user_id', 'created_at'),
        sa.Index('grade_one_appeal', 'answer_id', unique=True, postgresql_where=sa.text('answer_id IS NOT NULL')),
        sa.Index('guardrail_one_appeal', 'event_id', unique=True, postgresql_where=sa.text('event_id IS NOT NULL')),
    )

class Approvals(Base):
    __tablename__ = 'approvals'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    appeal_id = sa.Column(pg.UUID(as_uuid=True), unique=True, nullable=False)
    course_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    instructor_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    thread_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    review_status = sa.Column(sa.Text(), sa.CheckConstraint("review_status IN ('queued','ready','deferred')"), server_default=sa.text("'queued'"), nullable=False)
    review_reason = sa.Column(sa.Text(), nullable=True)
    decision = sa.Column(sa.Text(), sa.CheckConstraint("decision IN ('correct','maintain','proper','improper')"), nullable=True)
    reason = sa.Column(sa.Text(), nullable=True)
    corrected_score = sa.Column(sa.Numeric(), sa.CheckConstraint('corrected_score>=0'), nullable=True)
    decided_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    applied_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.ForeignKeyConstraint(['appeal_id', 'course_id'], ['appeals.id', 'appeals.course_id']),
        sa.ForeignKeyConstraint(['course_id', 'instructor_id'], ['course_instructors.course_id', 'course_instructors.instructor_id']),
        sa.CheckConstraint("(decision IS NULL AND decided_at IS NULL AND applied_at IS NULL) OR (decision IS NOT NULL AND decided_at IS NOT NULL AND NULLIF(btrim(reason),'') IS NOT NULL)"),
        sa.CheckConstraint("(decision IS NOT DISTINCT FROM 'correct')=(corrected_score IS NOT NULL)"),
        sa.Index('pending_reviews', 'instructor_id', 'course_id', postgresql_where=sa.text('decision IS NULL')),
    )

class GuardrailReplays(Base):
    __tablename__ = 'guardrail_replays'
    approval_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('approvals.id'), primary_key=True, nullable=False)
    status = sa.Column(sa.Text(), sa.CheckConstraint("status IN ('pending','running','completed','failed','non_replayable')"), nullable=False)
    claimed_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    result = sa.Column(pg.JSONB(), nullable=True)
    finished_at = sa.Column(sa.DateTime(timezone=True), nullable=True)

class Evaluations(Base):
    __tablename__ = 'evaluations'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    answer_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('answers.id'), nullable=False)
    stage = sa.Column(sa.Text(), sa.CheckConstraint("stage IN ('initial','recheck','final')"), nullable=False)
    approval_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('approvals.id'), nullable=True)
    score = sa.Column(sa.Numeric(), nullable=False)
    max_score = sa.Column(sa.Numeric(), sa.CheckConstraint('max_score>0'), nullable=False)
    reason = sa.Column(sa.Text(), nullable=True)
    model_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('models.id'), nullable=True)
    prompt_version = sa.Column(sa.Text(), nullable=True)
    request_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    is_current = sa.Column(sa.Boolean(), server_default=sa.text('false'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.CheckConstraint('score BETWEEN 0 AND max_score'),
        sa.CheckConstraint("stage <> 'recheck' OR NOT is_current"),
        sa.CheckConstraint("stage <> 'final' OR approval_id IS NOT NULL"),
        sa.UniqueConstraint('approval_id', 'stage'),
        sa.Index('single_current_grade', 'answer_id', unique=True, postgresql_where=sa.text('is_current')),
        sa.Index('single_initial_grade', 'answer_id', unique=True, postgresql_where=sa.text("stage='initial'")),
        sa.Index('grades', 'answer_id', 'created_at'),
    )

class EvaluationDetails(Base):
    __tablename__ = 'evaluation_details'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    evaluation_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('evaluations.id'), nullable=False)
    criterion_code = sa.Column(sa.Text(), nullable=False)
    points = sa.Column(sa.Numeric(), sa.CheckConstraint('points>0'), nullable=False)
    score = sa.Column(sa.Numeric(), nullable=False)
    evidence = sa.Column(sa.Text(), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('evaluation_id', 'criterion_code'),
        sa.CheckConstraint('score BETWEEN 0 AND points'),
    )

class LlmUsage(Base):
    __tablename__ = 'llm_usage'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    request_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    trace_id = sa.Column(sa.Text(), nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True)
    thread_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    exam_session_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('exam_sessions.id'), nullable=True)
    approval_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('approvals.id'), nullable=True)
    model_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('models.id'), nullable=False)
    call_id = sa.Column(sa.Text(), unique=True, nullable=False)
    feature = sa.Column(sa.Text(), nullable=False)
    input_tokens = sa.Column(sa.Integer(), sa.CheckConstraint('input_tokens>=0'), nullable=False)
    output_tokens = sa.Column(sa.Integer(), sa.CheckConstraint('output_tokens>=0'), nullable=False)
    input_per_million = sa.Column(sa.Numeric(), sa.CheckConstraint('input_per_million>=0'), nullable=True)
    output_per_million = sa.Column(sa.Numeric(), sa.CheckConstraint('output_per_million>=0'), nullable=True)
    cost_usd = sa.Column(sa.Numeric(), sa.CheckConstraint('cost_usd>=0'), nullable=True)
    estimated = sa.Column(sa.Boolean(), nullable=False)
    latency_ms = sa.Column(sa.Integer(), sa.CheckConstraint('latency_ms>=0'), nullable=True)
    prompt_version = sa.Column(sa.Text(), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.Index('request_cost', 'request_id'),
        sa.Index('learner_cost', 'user_id', 'created_at'),
    )

class EvaluationQuestions(Base):
    __tablename__ = 'evaluation_questions'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    code = sa.Column(sa.Text(), unique=True, nullable=False)
    question_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('questions.id'), nullable=True)
    payload = sa.Column(pg.JSONB(), nullable=False)
    expected = sa.Column(pg.JSONB(), nullable=False)
    reference_sources = sa.Column(pg.JSONB(), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)

class EvaluationRuns(Base):
    __tablename__ = 'evaluation_runs'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    prompt_version = sa.Column(sa.Text(), nullable=False)
    dataset_version = sa.Column(sa.Text(), nullable=False)
    config = sa.Column(pg.JSONB(), nullable=False)
    finished_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)

class ModelEvaluations(Base):
    __tablename__ = 'model_evaluations'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    run_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('evaluation_runs.id'), nullable=False)
    model_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('models.id'), nullable=False)
    evaluation_question_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('evaluation_questions.id'), nullable=False)
    request_id = sa.Column(pg.UUID(as_uuid=True), unique=True, nullable=False)
    response = sa.Column(sa.Text(), nullable=True)
    correct = sa.Column(sa.Boolean(), nullable=True)
    grounded = sa.Column(sa.Boolean(), nullable=True)
    blocked = sa.Column(sa.Boolean(), nullable=False)
    latency_ms = sa.Column(sa.Integer(), sa.CheckConstraint('latency_ms>=0'), nullable=True)
    error_message = sa.Column(sa.Text(), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('run_id', 'model_id', 'evaluation_question_id'),
    )

class AuditLogs(Base):
    __tablename__ = 'audit_logs'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    request_id = sa.Column(pg.UUID(as_uuid=True), nullable=False)
    trace_id = sa.Column(sa.Text(), nullable=False)
    user_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True)
    thread_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    exam_session_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('exam_sessions.id'), nullable=True)
    approval_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('approvals.id'), nullable=True)
    action = sa.Column(sa.Text(), nullable=False)
    entity_type = sa.Column(sa.Text(), nullable=False)
    entity_id = sa.Column(pg.UUID(as_uuid=True), nullable=True)
    changes = sa.Column(pg.JSONB(), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.Index('audit_time', 'created_at'),
    )

class VisionStatus(Base):
    __tablename__ = 'vision_status'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    exam_session_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('exam_sessions.id'), nullable=False)
    state = sa.Column(sa.Text(), nullable=False)
    screen_received_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    vision_received_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    model_version = sa.Column(sa.Text(), nullable=True)
    fps = sa.Column(pg.REAL(), sa.CheckConstraint('fps>=0'), nullable=True)
    last_inference_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    sent_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    confidence = sa.Column(pg.REAL(), sa.CheckConstraint('confidence BETWEEN 0 AND 1'), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('exam_session_id'),
    )

class VisionEvents(Base):
    __tablename__ = 'vision_events'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    exam_session_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('exam_sessions.id'), nullable=False)
    state = sa.Column(sa.Text(), sa.CheckConstraint("state IN ('present','away','camera_error','inference_error','disconnected','ended')"), nullable=False)
    model_version = sa.Column(sa.Text(), nullable=False)
    fps = sa.Column(pg.REAL(), sa.CheckConstraint('fps>=0'), nullable=True)
    last_inference_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    sent_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    confidence = sa.Column(pg.REAL(), sa.CheckConstraint('confidence BETWEEN 0 AND 1'), nullable=True)
    occurred_at = sa.Column(sa.DateTime(timezone=True), nullable=False)
    expires_at = sa.Column(sa.DateTime(timezone=True), nullable=True)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.Index('vision_time', 'exam_session_id', 'occurred_at'),
        sa.Index('vision_expiration', 'expires_at', postgresql_where=sa.text('expires_at IS NOT NULL')),
    )

class VisionDailyStats(Base):
    __tablename__ = 'vision_daily_stats'
    id = sa.Column(pg.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), primary_key=True, nullable=False)
    day = sa.Column(sa.Date(), nullable=False)
    course_id = sa.Column(pg.UUID(as_uuid=True), sa.ForeignKey('courses.id'), nullable=False)
    model_version = sa.Column(sa.Text(), nullable=False)
    state = sa.Column(sa.Text(), nullable=False)
    event_count = sa.Column(sa.BigInteger(), sa.CheckConstraint('event_count>=0'), nullable=False)
    created_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    updated_at = sa.Column(sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)
    __table_args__ = (
        sa.UniqueConstraint('day', 'course_id', 'model_version', 'state'),
    )
