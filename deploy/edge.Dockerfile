FROM node:24-alpine
WORKDIR /edge
COPY deploy/package.json deploy/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY worker/modal_proxy.ts worker/move_page.ts ./worker/
COPY sites ./sites
RUN CUTOVER=1 node sites/build.mjs
COPY deploy/edge.mjs ./
USER node
CMD ["node", "edge.mjs"]
