# GOAL: Make a document search engine, for this you gotta learn/do:
#       - file uploading using a fastapi module
#       - extracting text from a PDF
#       - many-to-many tables in the database and database indexing
#       - validating and splitting the search into a list of strings
#       - basic inverted index (a dictionary with the word as the key and a list of document names
#         containing that word as value)
#       - background tasks using a fastapi module

from fastapi import FastAPI, Request, Response, Depends, HTTPException, File, UploadFile
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, Float, select, ForeignKey, update, delete, insert
import uvicorn
from pathlib import Path
from pypdf import PdfReader
import itertools
import os
from dotenv import load_dotenv
import string

load_dotenv("oath.env")
app = FastAPI()

engine = create_engine(os.environ.get("DBURL"))
meta = MetaData()

users = Table(
    "users",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True)
)

words = Table(
    "words",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id")),
    Column("word", String)
)

documents = Table(
    "documents",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id")),
    Column("word_id", Integer, ForeignKey("words.id")),
    Column("document", String)
)

meta.create_all(engine)

@app.post("/temp_register/{user_num}")
async def temp_register(user_num: int, response: Response):
    response.set_cookie(
        key="user_num",
        value=str(user_num), # remember to convert it back to an int
        httponly=True,
        max_age=604_800
    )
    with engine.begin() as conn:
        user_entry = insert(users)
        conn.execute(user_entry)
    return "you're in"

@app.post("/upload_directory")
async def upload_directory(files: list[UploadFile], req: Request):
    user_num = req.cookies.get("user_num")
    upload_dir = Path(f"megadirectory/user{user_num}")
    upload_dir.mkdir(parents=True, exist_ok=True)

    accepted_formats = [".txt", ".pdf"]
    for file in files:
        if file.filename[-4:] not in accepted_formats:
            raise HTTPException(403, "file format not supported (yet)")
        else:
            file_path = upload_dir / file.filename # pathlib makes it so that division makes a file path
            file_path.write_bytes(await file.read()) # false warning

    return "files uploaded"

async def files_to_text(files: Path, user_num: str):
    files_to_str = []
    for file in files.iterdir():
        if file.name[-4:] == ".txt":
            with open(f"megadirectory/user{user_num}/{file.name}", "r", encoding="utf-8") as doc:
                in_memory_str = doc.read()
                clean_text = in_memory_str.translate(str.maketrans('', '', string.punctuation))
                text_list = clean_text.lower().split()
                files_to_str.append((file.name, text_list))
        else:
            pdf = PdfReader(f"megadirectory/user{user_num}/{file.name}")
            full_text = ""
            for page in pdf.pages:
                full_text += page.extract_text() + "\n"
                text_list = full_text.lower().split()
                files_to_str.append((file.name, text_list))

    return files_to_str

@app.post("/search_files/{search_query}")
async def search_files(req: Request, search_query: str):
    user_num = req.cookies.get("user_num")
    dir_path = Path(f"megadirectory/user{user_num}")
    inverted_index = {}
    search_words = []
    if " " in search_query:
        search_words = search_query.split()
    else:
        search_words.append(search_query)
    search_results = []

    if dir_path.exists() and dir_path.is_dir():
        with engine.begin() as conn:
            check_fetch = select(words.c.word).where(words.c.user_id == user_num)
            result = conn.execute(check_fetch).scalar()

        if result is None:
            files_to_str = await files_to_text(dir_path, user_num)
            only_texts = [packet[1] for packet in files_to_str]

            unpacking = itertools.chain.from_iterable(only_texts)
            all_words = list(set(unpacking))

            for word in all_words:
                inverted_index[word] = []

            for file in files_to_str:
                for word in all_words:
                    if word in file[1]:
                        inverted_index[word].append(file[0])

            for key in inverted_index:
                inverted_index[key] = list(set(inverted_index[key]))
            stop_words = [
                "a", "an", "the",
                "and", "or", "but",
                "is", "are", "was", "were",
                "be", "been", "being",
                "to", "of", "in", "on", "for",
                "with", "from", "by",
                "this", "that", "these", "those",
                "it", "its",
                "as", "at", "if",
                "not", "no",
                "you", "your",
                "i", "we", "they", "something"
            ]
            for word_key in list(inverted_index): # this list() thing prevents an error where the size of the thing
                                                  # you're iterating changes so it messes up which element it should
                                                  # iterate next
                if word_key in stop_words:
                    inverted_index.pop(word_key)

            await saving_inverted_index(inverted_index, int(user_num))
        else:
            with engine.begin() as conn:
                word_list = []
                for s_word in search_words:
                    word_select = (select(words.c.word)
                                    .where(words.c.user_id == user_num)
                                    .where(words.c.word == s_word))
                    word_result = conn.execute(word_select).scalar()
                    word_list.append(word_result)

                for word in word_list:
                    # CARRY ON: in the select statement, the where clause should go like:
                    # where documents.c.user_id = user_num AND documents.c.word = word
                    id_fetch = (select(words.c.id)
                                .where(words.c.user_id == user_num)
                                .where(words.c.word == word))
                    word_result = conn.execute(id_fetch).scalar()
                    documents_select = (select(documents.c.document)
                                        .where(documents.c.user_id == user_num)
                                        .where(documents.c.word_id == word_result))
                    documents_result = conn.execute(documents_select).scalars().all()
                    inverted_index[word] = documents_result


        for word in search_words:
            if word in inverted_index:
                search_results += inverted_index[word]

        return list(set(search_results))
    else:
        raise HTTPException(400, "sorry, we didn't find the directory")

async def saving_inverted_index(inverted_index: dict, user_num: int):
    with engine.begin() as conn:
        for word_key in inverted_index:
            word_insert = insert(words).values(user_id=user_num, word=word_key)
            result = conn.execute(word_insert)
            word_id = result.inserted_primary_key[0]
            for doc_val in inverted_index[word_key]:
                doc_insert = insert(documents).values(user_id=user_num, word_id=word_id, document=doc_val)
                conn.execute(doc_insert)


if __name__ == "__main__":
    uvicorn.run("main:app", reload=True)