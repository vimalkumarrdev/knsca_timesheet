### Building and running your application

Copy `.env.example` to `.env` and set strong values for `SECRET_KEY`,
`DB_PASSWORD`, and `DB_ROOT_PASSWORD`. Then build and start the app and MariaDB:

```bash
cp .env.example .env
docker compose up --build
```

Compose waits for MariaDB, applies migrations, collects static files, and starts
Gunicorn. The application is available at http://localhost:8000. Create an
administrator account with:

```bash
docker compose exec server python manage.py createsuperuser
```

Stop the services with `docker compose down`. The database and uploaded media
are kept in named volumes; to remove those data volumes as well, run
`docker compose down --volumes`.

### Deploying your application to the cloud

First, build your image, e.g.: `docker build -t myapp .`.
If your cloud uses a different CPU architecture than your development
machine (e.g., you are on a Mac M1 and your cloud provider is amd64),
you'll want to build the image for that platform, e.g.:
`docker build --platform=linux/amd64 -t myapp .`.

Then, push it to your registry, e.g. `docker push myregistry.com/myapp`.

Consult Docker's [getting started](https://docs.docker.com/go/get-started-sharing/)
docs for more detail on building and pushing.

### References
* [Docker's Python guide](https://docs.docker.com/language/python/)