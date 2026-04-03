from aiogram import Bot, Dispatcher, F
from aiogram.types import (Message, InlineKeyboardButton, InlineKeyboardMarkup,
                            CallbackQuery, ReplyKeyboardMarkup, KeyboardButton)
from aiogram.filters import Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
import asyncio
from sqlalchemy.orm import sessionmaker
from db import engine
from models import Subject, StudentProgress
from groq import Client
from dotenv import load_dotenv
import os

load_dotenv()

client = Client(api_key=os.getenv('GROQ_API'))
Session = sessionmaker(bind=engine)
session = Session()

class SubjectStates(StatesGroup):
    name = State()
    description = State()

class TutorStates(StatesGroup):
    learning = State()
    quiz = State()

dp = Dispatcher()


def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text='📚 Choose Subject'), KeyboardButton(text='📝 Quiz Mode')],
            [KeyboardButton(text='📈 My Progress'), KeyboardButton(text='➕ Add Subject')],
            [KeyboardButton(text='ℹ️ About Project')]
        ], resize_keyboard=True
    )

def cancel_kb():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text='❌ Cancel')]], resize_keyboard=True)


@dp.message(Command('start'))
async def start(message: Message):
    await message.answer("Welcome to AI Tutor! 🎓\nYour personal learning assistant.", reply_markup=main_menu())

@dp.message(F.text == '❌ Cancel')
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Returning to main menu.", reply_markup=main_menu())

@dp.message(F.text == 'ℹ️ About Project')
async def about(message: Message):
    text = (
        "📖 *AI Tutor Bot v2.0*\n\n"
        "Functions:\n"
        "• Learn subjects with AI\n"
        "• Take AI-generated quizzes\n"
        "• Track your learning history\n"
        "• Manage your own curriculum"
    )
    await message.answer(text, parse_mode="Markdown")


@dp.message(F.text == '📈 My Progress')
async def show_progress(message: Message):
    user_id = message.from_user.id
    history = session.query(StudentProgress).filter(StudentProgress.tg_id == user_id).order_by(StudentProgress.timestamp.desc()).limit(10).all()
    
    if not history:
        await message.answer("You haven't started learning yet. Pick a subject!")
        return

    report = "📊 *Your Recent Activity:*\n\n"
    for item in history:
        date = item.timestamp.strftime("%Y-%m-%d %H:%M")
        report += f"🔹 *{item.subject.name}*\n└ {item.action_type} ({date})\n\n"
    
    await message.answer(report, parse_mode="Markdown")

@dp.message(F.text == '➕ Add Subject')
async def add_start(message: Message, state: FSMContext):
    await message.answer("Enter subject name:", reply_markup=cancel_kb())
    await state.set_state(SubjectStates.name)

@dp.message(SubjectStates.name)
async def add_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Enter context for AI:")
    await state.set_state(SubjectStates.description)

@dp.message(SubjectStates.description)
async def add_finish(message: Message, state: FSMContext):
    data = await state.get_data()
    new_sub = Subject(name=data['name'], description=message.text)
    session.add(new_sub)
    session.commit()
    await message.answer(f"✅ '{data['name']}' added!", reply_markup=main_menu())
    await state.clear()

@dp.message(F.text == '📚 Choose Subject')
async def list_study(message: Message):
    subs = session.query(Subject).all()
    kb = [[InlineKeyboardButton(text=s.name, callback_data=f"st_{s.id}"), 
           InlineKeyboardButton(text="🗑", callback_data=f"dl_{s.id}")] for s in subs]
    await message.answer("Choose subject to LEARN:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith('st_'))
async def start_st(call: CallbackQuery, state: FSMContext):
    sub = session.get(Subject, int(call.data.split('_')[1]))
    await state.update_data(id=sub.id, name=sub.name, desc=sub.description)
    await state.set_state(TutorStates.learning)
    

    new_log = StudentProgress(tg_id=call.from_user.id, subject_id=sub.id, action_type="Started Lesson")
    session.add(new_log)
    session.commit()
    
    await call.message.answer(f"Learning {sub.name}. Ask me anything!", reply_markup=cancel_kb())
    await call.answer()

@dp.message(F.text == '📝 Quiz Mode')
async def list_quiz(message: Message):
    subs = session.query(Subject).all()
    kb = [[InlineKeyboardButton(text=f"Quiz: {s.name}", callback_data=f"qz_{s.id}")] for s in subs]
    await message.answer("Choose subject for QUIZ:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith('qz_'))
async def start_qz(call: CallbackQuery, state: FSMContext, bot: Bot):
    sub = session.get(Subject, int(call.data.split('_')[1]))
    await state.update_data(id=sub.id, name=sub.name, desc=sub.description)
    await state.set_state(TutorStates.quiz)
    
    await bot.send_chat_action(call.message.chat.id, "typing")
    prompt = f"Ask a simple test question about {sub.name}."
    chat = client.chat.completions.create(model="llama-3.3-70b-versatile", messages=[{"role":"user", "content":prompt}])
    
    await call.message.answer(chat.choices[0].message.content, reply_markup=cancel_kb())
    await call.answer()


@dp.message(TutorStates.learning)
async def chat_learn(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await bot.send_chat_action(message.chat.id, "typing")
    res = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role":"system", "content":f"Tutor for {data['name']}"}, {"role":"user", "content":message.text}]
    )
    await message.answer(res.choices[0].message.content)

@dp.message(TutorStates.quiz)
async def chat_quiz(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await bot.send_chat_action(message.chat.id, "typing")
    res = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role":"system", "content":f"Check quiz answer for {data['name']}"}, {"role":"user", "content":message.text}]
    )

    new_log = StudentProgress(tg_id=message.from_user.id, subject_id=data['id'], action_type="Answered Quiz Question")
    session.add(new_log)
    session.commit()
    
    await message.answer(res.choices[0].message.content)

@dp.callback_query(F.data.startswith('dl_'))
async def delete(call: CallbackQuery):
    sub = session.get(Subject, int(call.data.split('_')[1]))
    session.delete(sub)
    session.commit()
    await call.message.delete()

async def main():
    print("Bot started...")
    bot = Bot(token='8515167771:AAEnUgTF5DMOalUmR_5CdH0Slw4bNKBZYJA')
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())