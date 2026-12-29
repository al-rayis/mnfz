export default {
  fetch(request) {
    const url = new URL(request.url);
    url.hostname = 'mnfz.org';
    return Response.redirect(url.toString(), 301);
  },
};
