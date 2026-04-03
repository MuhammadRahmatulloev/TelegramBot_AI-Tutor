from sqlalchemy import Column, Integer, BigInteger, String, ForeignKey, Text, DateTime
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime
from db import engine

Base = declarative_base()

class Subject(Base):
    __tablename__ = 'subjects'
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    description = Column(Text)

    progress_records = relationship("StudentProgress", back_populates='subject', cascade="all, delete-orphan")

class StudentProgress(Base):
    __tablename__ = 'student_progress'
    id = Column(Integer, primary_key=True)
    tg_id = Column(BigInteger)
    subject_id = Column(Integer, ForeignKey('subjects.id'))
    action_type = Column(String(50))  # "Lesson" или "Quiz Score: 5/5"
    timestamp = Column(DateTime, default=datetime.now)

    subject = relationship("Subject", back_populates='progress_records')

Base.metadata.create_all(engine)