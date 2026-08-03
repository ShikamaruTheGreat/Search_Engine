This project is basically like a grep command, but focused on searching from multiple documents rather than one

So, right now, this project has no infrastructure stuff like authentication, authorisation, rate limiting, CORs etc.

I just focused on learning and getting the inverted index right, as well as saving it to the database for faster output to the user

There is one limitation for the user, it's that they can only upload multiple files, not multiple directories and have one directory in the application that is in their name.

Then they can search from those files, using words that they think are present there, the first time they search, the inverted index is getting created and saved to the database, so it would take quite some time to get an output of what documents have that file, but after the first time it's much faster cause the documents are selectively being fetched from the database, based on the search query/input of the user.