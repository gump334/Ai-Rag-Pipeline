FROM node:20-alpine AS build
WORKDIR /build
COPY package.json ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /build/dist /usr/share/nginx/html
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
# LLM_UPSTREAM is substituted into the template by the nginx entrypoint
ENV LLM_UPSTREAM=http://ollama:11434
EXPOSE 80
