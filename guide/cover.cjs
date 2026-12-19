'use strict'
// The header and the medallion on the book use the same unmodified artwork.
function book(label,logo){
 const stars=[[50,167,4],[174,108,5],[209,239,4],[212,85,2.4],[96,110,2],[77,255,3],[145,285,1.7],[218,161,1.6],[111,246,1.6],[168,128,1.5],[84,133,2.6],[187,263,1.9],[62,203,1.9],[124,125,1.3],[57,118,1.7],[202,181,1.7]]
 return `<svg class="book" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 510 438" fill="none" aria-hidden="true">
 <defs>
 <linearGradient id="lilac" x1="0" x2="0.9" y1="0" y2="1"><stop stop-color="#958af9"/><stop offset=".34" stop-color="#7460e0"/><stop offset=".8" stop-color="#5241bc"/><stop offset="1" stop-color="#4934a7"/></linearGradient>
 <linearGradient id="spine"><stop stop-color="#493596"/><stop offset=".22" stop-color="#8676e4"/><stop offset=".52" stop-color="#9583f1"/><stop offset=".69" stop-color="#705bcb"/><stop offset=".8" stop-color="#6551bf"/><stop offset=".94" stop-color="#9687f7"/><stop offset="1" stop-color="#9181eb" stop-opacity="0"/></linearGradient>
 <linearGradient id="paper"><stop stop-color="#726a8f"/><stop offset=".04" stop-color="#ccc6e1"/><stop offset=".16" stop-color="#f8f6ff"/><stop offset=".74" stop-color="white"/><stop offset="1" stop-color="#d5d0e4"/></linearGradient>
 <linearGradient id="tag" x1="0" x2=".2" y1="0" y2="1"><stop stop-color="#217c9d"/><stop offset=".12" stop-color="#60edea"/><stop offset=".7" stop-color="#11b9cd"/><stop offset="1" stop-color="#0c91b3"/></linearGradient>
 <filter id="shade" x="-60%" y="-50%" width="220%" height="230%"><feGaussianBlur stdDeviation="13"/></filter>
 <filter id="soft" x="-30%" y="-30%" width="180%" height="180%"><feGaussianBlur stdDeviation="3"/></filter>
 <clipPath id="jacket"><rect width="247" height="322" rx="6"/></clipPath>
 <clipPath id="seal"><circle cx="133" cy="185" r="73"/></clipPath>
 </defs>
 <g transform="matrix(.985 .215 -.285 .936 175 19)">
 <rect x="-7" y="33" width="247" height="325" rx="13" fill="#21134f" opacity=".27" filter="url(#shade)"/>
 <rect x="-5" y="17" width="246" height="327" rx="10" fill="#251646" opacity=".36" filter="url(#soft)"/>
 <path d="M-1 14Q-1 4 9 2H239V338Q239 343 234 343H8Q-4 343-4 330Z" fill="#36227e"/>
 <path d="M3 318L245 304L240 340H8Q-2 340 3 318" fill="#5f46bd"/>
 <path d="M10 312H243L242 319L236 338H10Q-3 337 3 320Z" fill="url(#paper)"/>
 ${Array.from({length:7},(_,i)=>`<path d="M8 ${323+i*2}H${240-i*.62}" stroke="#797288" opacity="${.11+.045*(i%3)}" stroke-width=".58"/>`).join('')}
 <path d="m8 318 234-1-2 11H10Q4 328 8 318" fill="#332866" opacity=".2" filter="url(#soft)"/>
 <path d="M176 330h22l-5 47-11-7-11 7Z" fill="url(#tag)"/>
 <path d="m176 330-5 47M197 330l-4 47" stroke="#a3fffd" opacity=".65" stroke-width=".8"/>
 <path d="M6 339Q-6 338-4 321L-1 15Q-1 0 11 0H241Q247 0 247 6V316Q247 322 241 322H11Q-1 322 3 333Z" fill="url(#lilac)"/>
 <g clip-path="url(#jacket)">
 <g transform="rotate(-37 135 183)" stroke="#d3cbff" stroke-width=".9">
 ${[121,145,170,194,225].map((w,i)=>`<ellipse cx="135" cy="183" rx="${w}" ry="${w*.46}" opacity="${.68-.094*i}"/>`).join('')}
 <circle cx="221" cy="144" r="3" fill="#e1dfff"/><circle cx="-10" cy="183" r="4" fill="#c6bdff"/><circle cx="25" cy="201" r="2" fill="#fff"/>
 </g>
 ${stars.map(([x,y,d])=>`<path fill="white" opacity=".87" transform="translate(${x} ${y}) scale(${d})" d="M0-1Q.1-.12.94 0Q.1.12 0 1Q-.1.12-.94 0Q-.1-.12 0-1"/>`).join('')}
 <circle cx="133" cy="189" r="74" fill="#221053" filter="url(#soft)" opacity=".33"/>
 <circle cx="133" cy="185" r="75" fill="#fff" stroke="#e1dcff" stroke-width="1.5"/>
 <image x="60" y="112" width="146" height="146" href="${logo}" clip-path="url(#seal)"/>
 <g font-family="-apple-system,Segoe UI,sans-serif" fill="#fff">
 <text x="34" y="46" font-weight="650" font-size="29" letter-spacing="-1">Planeptune</text>
 <text x="34" y="75" font-weight="650" font-size="29" letter-spacing="-1">Studio</text>
 <text x="34" y="299" opacity=".94" font-size="11.5" font-weight="550">${label}</text>
 <path d="M205 290L214 288L222 290V301L214 299L205 301Z M214 288V299" stroke="#f4f3ff" stroke-width="1.25" fill="none" stroke-linejoin="round"/>
 </g>
 <path d="M0-2H23V322H0Z" fill="url(#spine)"/>
 </g>
 <path d="M0 308V9Q0 1 11 1H241Q246 1 246 6V315" stroke="#e6e1ff" stroke-width="1" opacity=".5"/>
 <path d="M15 1V320" stroke="#44348a" opacity=".37"/>
 <path d="M6 322H241Q247 322 247 317" stroke="#3a2b84" stroke-width="1.8" opacity=".8"/>
 </g></svg>`
}
module.exports=book
